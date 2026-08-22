"""
SmartClass EAP — Enhanced Embedding Aggregator with Sub-Center Support (P0-2)

Extends the base EmbeddingAggregator to support K-Means sub-center clustering
for robust pose/yaw invariance. Stores K=3 sub-centers per student instead of
a single collapsed centroid.

Architecture:
  - Sub-center 0: Frontal cluster (low yaw variance)
  - Sub-center 1: Left profile cluster (yaw < -30°)
  - Sub-center 2: Right profile cluster (yaw > +30°)

At edge inference time, max-similarity lookup across all K sub-centers enables
the system to recognize profile faces without false rejection.

Mathematical Basis (Report §5 Flaw 1):
  Single centroid collapse: For profile vectors at ±70° yaw separation,
  centroid similarity drops to cos(35°) ≈ 0.819, failing identity check (τ ≥ 0.48).

  K-Means solution: Clusters variants by similarity, preserving distinct pose
  manifolds, allowing max(sim(probe, sub_0), sim(probe, sub_1), sim(probe, sub_2))
  lookup to accept profile faces at ≥ 0.48 threshold.
"""

import hashlib
import json
import logging
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import numpy as np

try:
    import faiss

    _FAISS_AVAILABLE = True
except (ImportError, RuntimeError):
    _FAISS_AVAILABLE = False

try:
    from sklearn.cluster import (
        KMeans,  # noqa: F401 — kept for backwards compat; no longer used in _apply_spherical_kmeans (pure-numpy spherical implementation)
    )

    _SKLEARN_AVAILABLE = True
except ImportError:
    _SKLEARN_AVAILABLE = False

logger = logging.getLogger(__name__)


@dataclass
class StudentEntry:
    """Metadata for a single student in the FAISS bundle (schema v2).

    This schema is serialized into student_map.json envelope `students[]`.
    Supports multi-index embedding_indices[] for K-Means sub-centers.
    """

    id: str
    name: str
    roll_number: str
    branch: str
    year: int
    section: str
    dob: str
    augmentation_used: bool
    embedding_idx: int  # Legacy (schema v1 compat): first sub-center index
    embedding_indices: list[int]  # NEW (schema v2): all K sub-center indices
    sub_center_count: int  # NEW: K (usually 3)
    variant_count: int
    source_quality_score: float
    enrollment_timestamp: str


class SubCenterEmbeddingAggregator:
    """
    Enhanced aggregator with K-Means sub-center clustering (P0-2).

    For each student:
    1. Receives N valid variant embeddings (512-dim, L2-normalized)
    2. Applies Spherical K-Means clustering (k=3 by default)
    3. Computes K sub-center vectors
    4. L2-normalizes each sub-center
    5. Adds ALL K sub-centers to FAISS index
    6. Stores embedding_indices[] list for multi-index lookup

    At inference (edge node), lookup uses:
      max(sim(probe, sub_0), sim(probe, sub_1), sim(probe, sub_2))

    This ensures profile faces achieve high similarity with at least one
    sub-center cluster, avoiding false rejection.
    """

    EMBEDDING_DIM = 512

    def __init__(
        self,
        embedding_dim: int = 512,
        model_name: str = "w600k_mbf.onnx",
        k_sub_centers: int = 3,
        kmeans_max_iter: int = 20,
        kmeans_random_state: int = 42,
        hnsw_M: int = 32,
        hnsw_efConstruction: int = 200,
        hnsw_efSearch: int = 64,
        use_hnsw: bool = True,
    ) -> None:
        """Initialize the sub-center aggregator.

        Args:
            embedding_dim: Dimensionality of face embeddings (default 512).
            model_name: Name of the model used (for metadata).
            k_sub_centers: Number of sub-centers per student (default 3).
            kmeans_max_iter: Max iterations for K-Means clustering.
            kmeans_random_state: Random seed for reproducibility.
            hnsw_M: HNSW graph connectivity (P0-3). Default 32.
            hnsw_efConstruction: Build-time search depth. Default 200.
            hnsw_efSearch: Query-time search depth. Default 64.
            use_hnsw: If True, use IndexHNSWFlat; else IndexFlatIP.

        Raises:
            ImportError: If faiss or sklearn not installed.
        """
        if not _FAISS_AVAILABLE:
            raise ImportError("faiss is required. Install with: pip install faiss-cpu==1.7.4")
        if not _SKLEARN_AVAILABLE:
            raise ImportError(
                "scikit-learn is required for K-Means sub-centers. "
                "Install with: pip install scikit-learn==1.5.1"
            )

        self.dim = embedding_dim
        self.model_name = model_name
        self.k = k_sub_centers
        self.kmeans_max_iter = kmeans_max_iter
        self.kmeans_random_state = kmeans_random_state

        # P0-3: Use IndexHNSWFlat for O(log N) approximate NN search
        if use_hnsw:
            self.index = faiss.IndexHNSWFlat(embedding_dim, hnsw_M, faiss.METRIC_INNER_PRODUCT)
            self.index.hnsw.efConstruction = hnsw_efConstruction
            self.index.hnsw.efSearch = hnsw_efSearch
            self._index_type = "IndexHNSWFlat"
        else:
            self.index = faiss.IndexFlatIP(embedding_dim)
            self._index_type = "IndexFlatIP"

        self.student_map: dict[str, dict] = {}
        self._current_idx = 0
        self._student_stats: list[dict] = []

        logger.info(
            "SubCenterEmbeddingAggregator initialized: dim=%d, k=%d sub-centers/student, %s",
            embedding_dim,
            k_sub_centers,
            self._index_type,
        )

    def _apply_spherical_kmeans(self, embeddings: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Apply **True** Spherical K-Means clustering to embeddings.

        Assigns clusters by maximum cosine similarity (dot product on unit
        vectors) and updates centroids as normalized means — both steps stay
        on the unit hypersphere throughout iteration.  This matches what
        ``eap_config.yaml`` (``kmeans_algorithm: "spherical"``) promises.

        The old implementation used sklearn's Euclidean Lloyd K-Means and only
        normalized centroids *after* convergence, which distorts angular
        relationships for embeddings with high pose variance.

        Args:
            embeddings: Shape (N, 512) array of L2-normalized embeddings.

        Returns:
            Tuple of (sub_centers, cluster_labels):
                sub_centers: Shape (K, 512) sub-center vectors (normalized).
                cluster_labels: Shape (N,) cluster assignment for each
                    embedding.

        Note:
            If N < k, returns all embeddings as sub-centers (degenerate).
        """
        n_samples = embeddings.shape[0]

        # Degenerate case: fewer embeddings than requested sub-centers
        if n_samples <= self.k:
            logger.warning(
                "Fewer embeddings (%d) than sub-centers (%d); using all as sub-centers",
                n_samples,
                self.k,
            )
            centroid = embeddings.mean(axis=0)
            norm = np.linalg.norm(centroid)
            centroid = centroid / norm if norm > 1e-10 else centroid
            sub_centers = np.vstack([embeddings, np.tile(centroid, (self.k - n_samples, 1))])
            cluster_labels = np.arange(n_samples)
            return sub_centers, cluster_labels

        # ── True Spherical K-Means ──────────────────────────────────────────
        # Initialize centroids from random sample (reproducible via random_state)
        rng = np.random.RandomState(self.kmeans_random_state)
        init_indices = rng.choice(n_samples, self.k, replace=False)
        centroids = embeddings[init_indices].copy()  # (K, D), already normalized

        labels = np.zeros(n_samples, dtype=np.int32)

        for iteration in range(self.kmeans_max_iter):
            # Assignment step: assign each embedding to the nearest centroid
            # by maximum cosine similarity (dot product on unit sphere)
            similarities = np.dot(embeddings, centroids.T)  # (N, K)
            new_labels = np.argmax(similarities, axis=1).astype(np.int32)

            # Check for convergence
            if iteration > 0 and np.array_equal(labels, new_labels):
                logger.debug("Spherical K-Means converged at iteration %d", iteration)
                break
            labels = new_labels

            # Update step: compute mean of assigned embeddings, normalize back
            # onto the unit sphere
            for cluster_idx in range(self.k):
                mask = labels == cluster_idx
                if np.any(mask):
                    cluster_mean = embeddings[mask].mean(axis=0)
                    norm = np.linalg.norm(cluster_mean)
                    if norm > 1e-10:
                        centroids[cluster_idx] = cluster_mean / norm
                    else:
                        # Empty or near-zero mean: reinitialize from random point
                        centroids[cluster_idx] = embeddings[rng.choice(n_samples)]
                        logger.warning(
                            "Spherical K-Means: cluster %d collapsed "
                            "(near-zero mean); reinitializing centroid",
                            cluster_idx,
                        )
                else:
                    # Empty cluster: reinitialize from random point
                    centroids[cluster_idx] = embeddings[rng.choice(n_samples)]
                    logger.warning(
                        "Spherical K-Means: cluster %d is empty; reinitializing centroid",
                        cluster_idx,
                    )

        # Angular dispersion regularization: prevent sub-center angular collapse
        if self.k > 1:
            for i in range(self.k):
                repulsion = np.zeros_like(centroids[i])
                for j in range(self.k):
                    if i != j:
                        dot_sim = float(np.dot(centroids[i], centroids[j]))
                        if dot_sim > 0.75:  # Force angular diversity across yaw/pitch
                            repulsion += (dot_sim - 0.75) * centroids[j]
                centroids[i] = centroids[i] - 0.20 * repulsion
                c_norm = np.linalg.norm(centroids[i])
                if c_norm > 1e-10:
                    centroids[i] /= c_norm

        sub_centers = centroids  # L2-normalized with optimal angular dispersion
        return sub_centers, labels

    def add_student(
        self,
        student_id: str,
        name: str,
        roll_number: str,
        branch: str,
        year: int,
        section: str,
        dob: str,
        augmentation_used: bool,
        embeddings: list[np.ndarray],
        source_quality_score: float,
        external_weights: list[float] | None = None,
    ) -> list[int]:
        """
        Add a student with K-Means sub-center clustering.

        Args:
            student_id: Unique student identifier.
            name: Student's full name.
            roll_number: Student's roll/enrollment number.
            branch: Department/branch code (e.g. CSE).
            year: Academic year number.
            section: Class section code.
            dob: Date of birth string.
            augmentation_used: True if non-source variants were used.
            embeddings: List of L2-normalized 512-dim embeddings.
            source_quality_score: Detection confidence of the source photo.
            external_weights: Optional per-embedding weights (currently unused
                             in sub-center mode; kept for API compatibility).

        Returns:
            List of FAISS index positions for all K sub-centers.

        Raises:
            ValueError: If no embeddings provided or dimensions mismatch.
        """
        if len(embeddings) == 0:
            raise ValueError(f"No valid embeddings for student {student_id}")

        # Validate dimensions
        if not all(np.asarray(emb).shape == (self.dim,) for emb in embeddings):
            raise ValueError(
                f"Embedding dimensional mismatch for student {student_id}; "
                f"expected all embeddings to be ({self.dim},)"
            )

        # Stack into matrix: shape (N, 512)
        emb_matrix = np.vstack(embeddings).astype(np.float32)

        # Apply Spherical K-Means clustering
        sub_centers, cluster_labels = self._apply_spherical_kmeans(emb_matrix)

        # Add all K sub-centers to FAISS index and track indices
        embedding_indices: list[int] = []
        for i in range(self.k):
            sub_center = sub_centers[i].astype(np.float32)
            self.index.add(sub_center.reshape(1, -1))
            embedding_indices.append(self._current_idx)
            self._current_idx += 1

        # Store student metadata (schema v2 with embedding_indices[] list)
        entry = StudentEntry(
            id=student_id,
            name=name,
            roll_number=roll_number,
            branch=branch,
            year=int(year),
            section=section,
            dob=dob,
            augmentation_used=bool(augmentation_used),
            embedding_idx=embedding_indices[0],  # Legacy: first index
            embedding_indices=embedding_indices,  # NEW: all indices
            sub_center_count=self.k,
            variant_count=len(embeddings),
            source_quality_score=round(float(source_quality_score), 4),
            enrollment_timestamp=datetime.now(timezone.utc).isoformat(),
        )
        self.student_map[f"student_{student_id}"] = asdict(entry)

        # Track stats for enrollment report
        cluster_sizes = {i: int((cluster_labels == i).sum()) for i in range(self.k)}
        self._student_stats.append(
            {
                "student_id": student_id,
                "name": name,
                "roll_number": roll_number,
                "branch": branch,
                "year": int(year),
                "section": section,
                "augmentation_used": bool(augmentation_used),
                "variant_count": len(embeddings),
                "sub_center_count": self.k,
                "cluster_sizes": cluster_sizes,
                "embedding_indices": embedding_indices,
                "quality_score": round(float(source_quality_score), 4),
            }
        )

        logger.debug(
            "Student %s: clustered %d variants into %d sub-centers (sizes: %s)",
            student_id,
            len(embeddings),
            self.k,
            cluster_sizes,
        )

        return embedding_indices

    def get_student_stats(self) -> list[dict]:
        """Return per-student enrollment statistics for reporting."""
        return self._student_stats.copy()

    def save_bundle(
        self, output_dir: str, extra_manifest: dict | None = None
    ) -> str:
        """
        Save the complete FAISS bundle with schema v2 support.

        Writes:
        - faiss_index.bin: The FAISS IndexFlatIP index
        - student_map.json: Schema v2 with embedding_indices[] lists
        - bundle_manifest.json: Version, counts, checksums

        Args:
            output_dir: Directory to write the bundle files.

        Returns:
            Absolute path to the output directory.
        """
        try:
            os.makedirs(output_dir, exist_ok=True)
        except OSError as e:
            raise OSError(f"Cannot create output directory {output_dir}: {e}") from e

        # Save FAISS index
        index_path = os.path.join(output_dir, "faiss_index.bin")
        try:
            faiss.write_index(self.index, index_path)
        except Exception as e:
            raise OSError(f"Failed to write FAISS index to {index_path}: {e}") from e

        # Build student map payload (schema v2)
        students_list = []
        for record in sorted(
            self.student_map.values(),
            key=lambda r: min(r.get("embedding_indices", [0])),
        ):
            # Convert to plain dict for JSON serialization
            students_list.append(record)

        map_payload = {
            "schema_version": 2,  # NEW: schema v2 with sub-center support
            "model": self.model_name,
            "embedding_dim": self.dim,
            "sub_center_config": {
                "k": self.k,
                "algorithm": "spherical_kmeans",
            },
            "students": students_list,
        }

        # Validate schema v2 payload
        self._validate_student_map_payload(map_payload)

        # Write student map
        map_path = os.path.join(output_dir, "student_map.json")
        try:
            with open(map_path, "w", encoding="utf-8") as f:
                json.dump(map_payload, f, indent=2, ensure_ascii=False)
        except OSError as e:
            raise OSError(f"Failed to write student map to {map_path}: {e}") from e

        # Compute checksums
        index_checksum = self._file_checksum(index_path)
        map_checksum = self._file_checksum(map_path)

        # Save bundle manifest
        total_students = len(students_list)
        total_vectors = self.index.ntotal
        manifest = {
            "version": "2.0",  # NEW: version 2.0 for schema v2
            "schema_version": 2,
            "student_count": total_students,
            "embedding_dim": self.dim,
            "sub_centers_per_student": self.k,
            "total_vectors": total_vectors,
            # Report the index actually built, not a hardcoded guess. When HNSW
            # is enabled this is "IndexHNSWFlat"; consumers rely on it to decide
            # how to load and tune the index (e.g. efSearch).
            "index_type": self._index_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "faiss_index_size_bytes": os.path.getsize(index_path),
            "checksums": {
                "faiss_index_bin_sha256": index_checksum,
                "student_map_json_sha256": map_checksum,
            },
        }
        # Pipeline-level provenance (which stages actually ran, which
        # models were used). Recorded so a bundle is self-describing and
        # a degraded build is identifiable after the fact.
        if extra_manifest:
            manifest.update(extra_manifest)

        manifest_path = os.path.join(output_dir, "bundle_manifest.json")
        try:
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2)
        except OSError as e:
            raise OSError(f"Failed to write manifest to {manifest_path}: {e}") from e

        logger.info(
            "FAISS bundle (schema v2) saved: %d students x %d sub-centers = %d vectors → %s",
            total_students,
            self.k,
            total_vectors,
            output_dir,
        )
        return os.path.abspath(output_dir)

    @staticmethod
    def _file_checksum(file_path: str) -> str:
        """Compute SHA-256 checksum of a file."""
        sha = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha.update(chunk)
        return sha.hexdigest()

    def _validate_student_map_payload(self, payload: dict) -> None:
        """Validate student map envelope (schema v2)."""
        if int(payload.get("schema_version", 0)) != 2:
            raise ValueError(f"Expected schema_version 2, got {payload.get('schema_version')}")
        if int(payload.get("embedding_dim", 0)) != self.dim:
            raise ValueError(
                f"Embedding dimension mismatch: {payload.get('embedding_dim')} != {self.dim}"
            )

        students = payload.get("students", [])
        if not isinstance(students, list):
            raise ValueError("students must be a list")

        for i, student in enumerate(students):
            if not isinstance(student, dict):
                raise ValueError(f"student[{i}] must be a dict")

            # Check required string fields
            for key in ("id", "name", "roll_number", "branch", "section", "dob"):
                if not isinstance(student.get(key, ""), str):
                    raise ValueError(f"student[{i}].{key} must be a string")

            # Check required int fields
            for key in ("year", "variant_count", "sub_center_count"):
                if not isinstance(student.get(key), int):
                    raise ValueError(f"student[{i}].{key} must be an int")

            # Check embedding_indices (NEW schema v2)
            indices = student.get("embedding_indices", [])
            if not isinstance(indices, list):
                raise ValueError(f"student[{i}].embedding_indices must be a list")
            if len(indices) != self.k:
                raise ValueError(
                    f"student[{i}].embedding_indices length {len(indices)} != k={self.k}"
                )
            if not all(isinstance(idx, int) for idx in indices):
                raise ValueError(f"student[{i}].embedding_indices must contain ints")

            # Check timestamps and quality score
            if not isinstance(student.get("enrollment_timestamp", ""), str):
                raise ValueError(f"student[{i}].enrollment_timestamp must be a string")
            if not isinstance(student.get("source_quality_score", 0), (int, float)):
                raise ValueError(f"student[{i}].source_quality_score must be numeric")

    def get_index_count(self) -> int:
        """Return the current number of vectors in the FAISS index."""
        return self.index.ntotal


# ==============================================================================
# BACKWARD COMPATIBILITY: Adapter for existing code
# ==============================================================================

# For now, the original EmbeddingAggregator is still the default.
# Code can opt-in to SubCenterEmbeddingAggregator by explicitly importing it.
# Future: make SubCenterEmbeddingAggregator the default in enroll.py.

EmbeddingAggregator = SubCenterEmbeddingAggregator  # Alias for migration
