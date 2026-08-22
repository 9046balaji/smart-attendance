"""
SmartClass EAP — Embedding Aggregator & FAISS Bundle Builder

Aggregates per-student embedding bundles into quality-weighted mean
embeddings and constructs the FAISS IndexFlatIP index.

Output format matches the edge node's faiss_search.py interface:
    - faiss_index.bin: IndexFlatIP with L2-normalized 512-dim float32 vectors
    - student_map.json: envelope with schema_version and students[] list
    - bundle_manifest.json: version, checksum, metadata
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
except ImportError:
    _FAISS_AVAILABLE = False

logger = logging.getLogger(__name__)


@dataclass
class StudentEntry:
    """Metadata for a single student in the FAISS bundle.

    This schema is serialized into student_map.json envelope `students[]`.
    """

    id: str
    name: str
    roll_number: str
    branch: str
    year: int
    section: str
    dob: str
    augmentation_used: bool
    embedding_idx: int
    variant_count: int
    source_quality_score: float
    enrollment_timestamp: str


class EmbeddingAggregator:
    """Aggregates embeddings and builds the FAISS vector store.

    For each student:
    1. Receives N valid variant embeddings (each 512-dim, L2-normalized)
    2. Computes centroid (mean of all embeddings)
    3. Computes quality weights (cosine similarity of each embedding to centroid)
    4. Computes quality-weighted mean embedding
    5. L2-normalizes the final embedding
    6. Adds to FAISS IndexFlatIP

    The IndexFlatIP performs inner product search on L2-normalized vectors,
    which is mathematically equivalent to cosine similarity search.
    """

    EMBEDDING_DIM = 512

    def __init__(
        self,
        embedding_dim: int = 512,
        model_name: str = "w600k_mbf.onnx",
        hnsw_M: int = 32,
        hnsw_efConstruction: int = 200,
        hnsw_efSearch: int = 64,
        use_hnsw: bool = True,
    ) -> None:
        """Initialize the embedding aggregator and FAISS index.

        Args:
            embedding_dim: Dimensionality of face embeddings (default 512).
            model_name: Model identifier for bundle metadata.
            hnsw_M: HNSW graph connectivity (P0-3). Default 32.
            hnsw_efConstruction: Build-time search depth. Default 200.
            hnsw_efSearch: Query-time search depth. Default 64.
            use_hnsw: If True, use IndexHNSWFlat; else IndexFlatIP.

        Raises:
            ImportError: If faiss is not installed.
        """
        if not _FAISS_AVAILABLE:
            raise ImportError(
                "faiss is required for FAISS bundle construction. "
                "Install with: pip install faiss-cpu==1.7.4"
            )

        self.dim = embedding_dim
        self.model_name = model_name

        # P0-3: Use IndexHNSWFlat for O(log N) approximate nearest-neighbor search
        if use_hnsw:
            self.index = faiss.IndexHNSWFlat(embedding_dim, hnsw_M, faiss.METRIC_INNER_PRODUCT)
            self.index.hnsw.efConstruction = hnsw_efConstruction
            self.index.hnsw.efSearch = hnsw_efSearch
            self._index_type = "IndexHNSWFlat"
            logger.info(
                "EmbeddingAggregator initialized: dim=%d, IndexHNSWFlat (M=%d, efC=%d, efS=%d)",
                embedding_dim,
                hnsw_M,
                hnsw_efConstruction,
                hnsw_efSearch,
            )
        else:
            self.index = faiss.IndexFlatIP(embedding_dim)
            self._index_type = "IndexFlatIP"
            logger.info("EmbeddingAggregator initialized: dim=%d, IndexFlatIP", embedding_dim)

        self.student_map: dict[str, dict] = {}
        self._current_idx = 0
        self._student_stats: list[dict] = []  # For enrollment report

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
    ) -> int:
        """Compute quality-weighted mean embedding and add to FAISS index.

        Args:
            student_id: Unique student identifier.
            name: Student's full name.
            roll_number: Student's roll/enrollment number.
            branch: Department/branch code (e.g. CSE).
            year: Academic year number.
            section: Class section code.
            dob: Date of birth string (optional; empty allowed).
            augmentation_used: True when at least one non-source variant was used.
            embeddings: List of L2-normalized 512-dim embeddings from valid
                        variants. Must contain at least 1 embedding.
            source_quality_score: Detection confidence of the source photo.
            external_weights: Optional per-embedding weights from orchestrator.
                              When provided and valid (same length, non-negative,
                              non-zero sum), these override centroid-sim weights.
                              When None or invalid, centroid-sim is used as fallback.

        Returns:
            The FAISS index position (integer) for this student.

        Raises:
            ValueError: If no embeddings provided or dimensions mismatch.
        """
        if len(embeddings) == 0:
            raise ValueError(f"No valid embeddings for student {student_id}")

        # Hard guard: enforce embedding dimensional consistency.
        if not all(np.asarray(emb).shape == (self.dim,) for emb in embeddings):
            raise ValueError(
                f"Embedding dimensional mismatch for student {student_id}; "
                f"expected all embeddings to be ({self.dim},)"
            )

        # Validate embedding dimensions
        for i, emb in enumerate(embeddings):
            if emb.shape != (self.dim,):
                raise ValueError(
                    f"Embedding {i} for student {student_id} has shape "
                    f"{emb.shape}, expected ({self.dim},)"
                )

        # Stack into matrix: shape (N, 512)
        emb_matrix = np.vstack(embeddings).astype(np.float32)

        # Determine weight mode and compute weights
        weight_mode = "centroid_sim"
        weights: np.ndarray | None = None

        # Try external weights first
        if external_weights is not None:
            if (
                len(external_weights) == len(embeddings)
                and all(w >= 0 for w in external_weights)
                and sum(external_weights) > 1e-6
            ):
                weights = np.array(external_weights, dtype=np.float32)
                weights = weights / weights.sum()
                weight_mode = "external"
            else:
                logger.warning(
                    "Student %s: invalid external_weights (len=%d vs %d embeddings, "
                    "sum=%.4f) — falling back to centroid_sim",
                    student_id,
                    len(external_weights),
                    len(embeddings),
                    sum(external_weights) if external_weights else 0.0,
                )

        # Step 1: Compute centroid (simple mean)
        centroid = emb_matrix.mean(axis=0)
        centroid_norm = np.linalg.norm(centroid)
        if centroid_norm < 1e-10:
            # Degenerate case: all embeddings cancel out
            logger.warning(
                "Student %s: centroid has near-zero norm, using unweighted mean",
                student_id,
            )
            final_embedding = centroid
            weights = np.ones(len(embeddings), dtype=np.float32) / len(embeddings)
            weight_mode = "uniform_fallback"
        else:
            centroid = centroid / centroid_norm

            if weights is None:
                # BUG-03 fix (audit): "source_sim" weighting replaces the circular "centroid_sim".
                #
                # Previous (centroid_sim): weights = (emb_matrix @ centroid).clip(min=0)
                # Problem: If the source photo is poor quality, all its augmented variants
                # also have poor embeddings. They cluster around a poor-quality centroid and
                # receive high weights relative to it — defeating quality filtering entirely.
                #
                # Correct (source_sim): anchor to emb_matrix[0], the original aligned face.
                # Augmentation variants are weighted by how similar they are to the original
                # face, not to each other. Reference: ArcFace paper Appendix (quality-aware
                # aggregation), MagFace (CVPR 2021) §3.2 — source confidence anchoring.
                source_emb = emb_matrix[0]  # Always the original aligned face crop
                weights = (emb_matrix @ source_emb).clip(min=0)
                weight_mode = "source_sim"

                weight_sum = weights.sum()
                if weight_sum < 1e-6:
                    # Fallback: uniform weights
                    weights = np.ones(len(embeddings), dtype=np.float32)
                    weights /= weights.sum()
                    weight_mode = "uniform_fallback"
                else:
                    weights /= weight_sum

            # Quality-weighted mean
            final_embedding = (weights[:, np.newaxis] * emb_matrix).sum(axis=0)

        # Step 4: L2-normalize for FAISS IndexFlatIP (cosine via inner product)
        final_norm = np.linalg.norm(final_embedding)
        if final_norm > 1e-10:
            final_embedding = final_embedding / final_norm
        final_embedding = final_embedding.astype(np.float32)

        # Step 5: Add to FAISS index
        self.index.add(final_embedding.reshape(1, -1))
        idx = self._current_idx

        # Step 6: Store student metadata (keyed by string index for edge compat)
        entry = StudentEntry(
            id=student_id,
            name=name,
            roll_number=roll_number,
            branch=branch,
            year=int(year),
            section=section,
            dob=dob,
            augmentation_used=bool(augmentation_used),
            embedding_idx=idx,
            variant_count=len(embeddings),
            source_quality_score=round(float(source_quality_score), 4),
            enrollment_timestamp=datetime.now(timezone.utc).isoformat(),
        )
        self.student_map[str(idx)] = asdict(entry)

        # Track stats for enrollment report (with weight diagnostics)
        weight_stats = (
            {
                "mean": float(np.mean(weights)),
                "min": float(np.min(weights)),
                "max": float(np.max(weights)),
            }
            if weights is not None
            else {}
        )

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
                "quality_score": round(float(source_quality_score), 4),
                "weight_mode": weight_mode,
                "weight_diagnostics": weight_stats,
            }
        )

        self._current_idx += 1
        return idx

    def get_student_stats(self) -> list[dict]:
        """Return per-student enrollment statistics for reporting.

        Returns:
            List of dicts with student_id, name, roll_number,
            variant_count, quality_score.
        """
        return self._student_stats.copy()

    def save_bundle(
        self, output_dir: str, extra_manifest: dict | None = None
    ) -> str:
        """Save the complete FAISS bundle to disk.

        Writes:
        - faiss_index.bin: The FAISS IndexFlatIP index
        - student_map.json: Student metadata keyed by string index
        - bundle_manifest.json: Version, counts, checksums

        Args:
            output_dir: Directory to write the bundle files.

        Returns:
            Absolute path to the output directory.

        Raises:
            OSError: If the directory cannot be created or files written.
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

        # Save student map (edge node reads this directly)
        sorted_entries = sorted(
            self.student_map.values(),
            key=lambda item: int(item.get("embedding_idx", 0)),
        )
        map_payload = {
            "schema_version": 1,
            "model": self.model_name,
            "embedding_dim": self.dim,
            "students": sorted_entries,
        }
        self._validate_student_map_payload(map_payload)
        map_path = os.path.join(output_dir, "student_map.json")
        try:
            with open(map_path, "w", encoding="utf-8") as f:
                json.dump(map_payload, f, indent=2, ensure_ascii=False)
        except OSError as e:
            raise OSError(f"Failed to write student map to {map_path}: {e}") from e

        # Compute checksums for manifest
        index_checksum = self._file_checksum(index_path)
        map_checksum = self._file_checksum(map_path)

        # Save bundle manifest
        manifest = {
            "version": "1.0",
            "student_count": self._current_idx,
            "embedding_dim": self.dim,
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
            "FAISS bundle saved: %d students → %s",
            self._current_idx,
            output_dir,
        )
        return os.path.abspath(output_dir)

    @staticmethod
    def _file_checksum(file_path: str) -> str:
        """Compute SHA-256 checksum of a file.

        Args:
            file_path: Path to the file.

        Returns:
            Hex-encoded SHA-256 hash.
        """
        sha = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha.update(chunk)
        return sha.hexdigest()

    def _validate_student_map_payload(self, payload: dict) -> None:
        """Validate student map envelope and student records before writing."""
        if int(payload.get("schema_version", 0)) < 1:
            raise ValueError("student_map schema_version must be >= 1")
        if int(payload.get("embedding_dim", 0)) != self.dim:
            raise ValueError(
                f"student_map embedding_dim mismatch: "
                f"payload={payload.get('embedding_dim')} expected={self.dim}"
            )
        students = payload.get("students")
        if not isinstance(students, list):
            raise ValueError("student_map students must be a list")

        required_str = ("id", "name", "roll_number", "branch", "section", "dob")
        for i, student in enumerate(students):
            if not isinstance(student, dict):
                raise ValueError(f"student[{i}] must be an object")
            for key in required_str:
                if not isinstance(student.get(key, ""), str):
                    raise ValueError(f"student[{i}].{key} must be a string")
            if not isinstance(student.get("year"), int):
                raise ValueError(f"student[{i}].year must be an integer")
            if not isinstance(student.get("augmentation_used"), bool):
                raise ValueError(f"student[{i}].augmentation_used must be boolean")
            if not isinstance(student.get("embedding_idx"), int):
                raise ValueError(f"student[{i}].embedding_idx must be an integer")
            if not isinstance(student.get("variant_count"), int):
                raise ValueError(f"student[{i}].variant_count must be an integer")
            if not isinstance(student.get("source_quality_score"), (int, float)):
                raise ValueError(f"student[{i}].source_quality_score must be numeric")
            if not isinstance(student.get("enrollment_timestamp", ""), str):
                raise ValueError(f"student[{i}].enrollment_timestamp must be a string")

    def get_index_count(self) -> int:
        """Return the current number of vectors in the FAISS index.

        Returns:
            Number of indexed student embeddings.
        """
        return self.index.ntotal
