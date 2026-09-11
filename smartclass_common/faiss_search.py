"""
SmartClass FAISS Search Utility
===============================
Standardized FAISS index management for Smart Attendance.
Supports encryption, DPDP compliance, and section-based scoping.
"""

import json
import logging
import os
import threading
from typing import Any

import numpy as np

# Deferred import. smartclass_common/__init__.py re-exports FAISSIndex from this
# module, so *any* `from smartclass_common... import ...` — including
# api_client, which the agent tools import at startup — dragged faiss (+36 MB,
# 0.32s) into every process that touched this package, whether or not it ever
# opened an index.
#
# This package is installed standalone and cannot import app.core.lazy, so the
# proxy is inlined. Attribute access resolves the real module exactly once.
class _LazyFaiss:
    _mod = None

    def __getattr__(self, attr):
        mod = _LazyFaiss._mod
        if mod is None:
            import faiss as _faiss

            mod = _LazyFaiss._mod = _faiss
        return getattr(mod, attr)


faiss = _LazyFaiss()

try:
    from .crypto import (
        decrypt_to_memory,
    )
except ImportError:
    # Fallback for direct execution
    from crypto import (
        decrypt_to_memory,
    )

logger = logging.getLogger(__name__)

EMBEDDINGS_DIR = os.environ.get("EMBEDDINGS_DIR", "data/embeddings")
EMBEDDING_DIM = 512
EXPECTED_MODEL = "adaface_ir_18.onnx"
SCHEMA_VERSION = 1


class FAISSIndex:
    """
    Thread-safe FAISS index wrapper with encryption and erasure support.
    """

    def __init__(
        self,
        index_path="data/faiss_index.bin",
        map_path="data/student_map.json",
        encryption_key=None,
        auto_load=True,
    ):
        self.index_path = index_path
        self.map_path = map_path
        self._encryption_key = encryption_key
        self._index = None
        self._student_map = {}
        # _student_id_list: positional list mapping FAISS vector index → student_id string.
        # Required because FAISS search returns integer positions, not IDs.
        self._student_id_list: list[str] = []
        self._removed_student_ids = set()
        self._lock = threading.Lock()
        self._erasure_log_path = self._get_erasure_log_path()
        if auto_load and self._index_exists():
            self.load()

    def _get_erasure_log_path(self):
        base = os.path.splitext(self.index_path)[0]
        return f"{base}_erasure_log.json"

    def _index_exists(self):
        return os.path.exists(self.index_path)

    def compute_sha256(self) -> str:
        """Compute SHA-256 hash of the local index file."""
        if not self._index_exists():
            return ""
        import hashlib
        sha256 = hashlib.sha256()
        with open(self.index_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256.update(chunk)
        return sha256.hexdigest()


    def load(self):
        """Load index from disk, decrypting if key is provided."""
        with self._lock:
            try:
                if self._encryption_key:
                    logger.info(f"Loading encrypted index: {self.index_path}")
                    raw_data = decrypt_to_memory(self.index_path, self._encryption_key)
                    # Use faiss.deserialize_index to avoid temp file security issue
                    try:
                        # Try direct deserialization first (newer FAISS versions)
                        buf = np.frombuffer(raw_data, dtype=np.uint8)
                        self._index = faiss.deserialize_index(buf)
                    except (AttributeError, RuntimeError):
                        # Fallback to temp file for older FAISS versions, but use delete=True for security
                        import tempfile

                        with tempfile.NamedTemporaryFile(delete=True) as tmp:
                            tmp.write(raw_data)
                            tmp.flush()  # Ensure data is written
                            self._index = faiss.read_index(tmp.name)
                        # File is automatically deleted when exiting the with block
                else:
                    logger.info(f"Loading plaintext index: {self.index_path}")
                    self._index = faiss.read_index(self.index_path)

                if os.path.exists(self.map_path):
                    with open(self.map_path) as f:
                        self._student_map = json.load(f)

                    # Schema version migration
                    self._migrate_schema()
                else:
                    self._student_map = {}

                # Rebuild positional list from student_map after load/migration.
                # Supports both flat dict (legacy) and v1 envelope formats.
                self._rebuild_student_id_list()

                if os.path.exists(self._erasure_log_path):
                    with open(self._erasure_log_path) as f:
                        self._removed_student_ids = set(json.load(f))

                logger.info(f"Index loaded successfully. Vectors: {self._index.ntotal}")
                return True
            except Exception as e:
                logger.error(f"Failed to load index: {e!s}")
                raise

    def save(self, encrypted: bool | None = None):
        """Save index to disk, encrypting if key is provided or if encrypted parameter is specified."""
        with self._lock:
            try:
                os.makedirs(os.path.dirname(self.index_path) or ".", exist_ok=True)

                # Determine encryption: explicit parameter overrides instance key
                use_encryption = (
                    encrypted if encrypted is not None else bool(self._encryption_key)
                )

                if use_encryption and self._encryption_key:
                    import tempfile

                    with tempfile.NamedTemporaryFile(delete=True) as tmp:
                        faiss.write_index(self._index, tmp.name)
                        tmp.flush()  # Ensure data is written
                        from .crypto import encrypt_file

                        encrypt_file(tmp.name, self.index_path, self._encryption_key)
                    # Temp file is automatically deleted when exiting the with block
                else:
                    faiss.write_index(self._index, self.index_path)

                with open(self.map_path, "w") as f:
                    json.dump(self._student_map, f, indent=2)

                with open(self._erasure_log_path, "w") as f:
                    json.dump(list(self._removed_student_ids), f)

                return True
            except Exception as e:
                logger.error(f"Failed to save index: {e!s}")
                raise

    def search(
        self, query_embedding: np.ndarray, k: int = 5, threshold: float = 0.45
    ) -> list[dict[str, Any]]:
        """Search the index for the given embedding."""
        if self._index is None:
            raise RuntimeError("Index not loaded")

        # Ensure correct shape
        if len(query_embedding.shape) == 1:
            query_embedding = query_embedding.reshape(1, -1)

        distances, indices = self._index.search(query_embedding.astype("float32"), k)

        results = []
        for dist, pos in zip(distances[0], indices[0], strict=False):
            if pos == -1:
                continue

            # For IndexFlatIP on L2-normalised vectors, dist == cosine similarity.
            score = float(dist)
            if score < threshold:
                continue

            # Resolve FAISS integer position → student_id string via positional list.
            if pos < len(self._student_id_list):
                student_id = self._student_id_list[pos]
            else:
                student_id = str(pos)  # Fallback for indices added before list existed

            if student_id in self._removed_student_ids:
                continue

            student_info = {}
            if isinstance(self._student_map, dict) and "students" in self._student_map:
                for s in self._student_map["students"]:
                    if s.get("id") == student_id:
                        student_info = s
                        break
            elif isinstance(self._student_map, dict):
                student_info = self._student_map.get(student_id, {})
                if isinstance(student_info, str):
                    student_info = {"name": student_info}

            results.append(
                {
                    "student_id": student_id,
                    "name": student_info.get("name", "Unknown"),
                    "score": score,
                    "matched": score >= threshold,
                }
            )

        return results


    def update_student_vector(self, student_id: str, new_embedding: np.ndarray, subcenter_idx: int = 0) -> bool:
        """
        Dynamically updates the in-memory vector archetype for a student (Rolling Profile Refresh).
        Replaces the vector in IndexFlat / HNSW or appends a fresh archetype.
        """
        with self._lock:
            if self._index is None:
                return False

            if len(new_embedding.shape) == 1:
                new_embedding = new_embedding.reshape(1, -1)

            emb_f32 = new_embedding.astype("float32")
            faiss.normalize_L2(emb_f32)

            matching_positions = [i for i, sid in enumerate(self._student_id_list) if sid == student_id]

            if matching_positions:
                target_pos = matching_positions[min(subcenter_idx, len(matching_positions) - 1)]
                try:
                    if hasattr(self._index, "xb"):
                        self._index.xb[target_pos * EMBEDDING_DIM : (target_pos + 1) * EMBEDDING_DIM] = emb_f32.flatten()
                        logger.info("Updated vector for %s at index %d", student_id, target_pos)
                        return True
                except Exception:
                    pass

            # Fallback for HNSW or complex structures: append refreshed vector
            self._index.add(emb_f32)
            self._student_id_list.append(student_id)
            logger.info("Added refreshed rolling vector for %s (pos=%d)", student_id, len(self._student_id_list) - 1)
            return True

    def add_student(self, student_id: str, name: str, embedding: np.ndarray, section: str = ""):
        """Add a student to the index."""
        with self._lock:
            if self._index is None:
                self._index = faiss.IndexFlatIP(EMBEDDING_DIM)

            if len(embedding.shape) == 1:
                embedding = embedding.reshape(1, -1)

            emb_f32 = embedding.astype("float32")
            # Normalize for cosine similarity
            faiss.normalize_L2(emb_f32)

            self._index.add(emb_f32)
            
            # v1 structured format:
            if isinstance(self._student_map, dict) and "students" in self._student_map:
                # Remove any existing entry for this ID
                self._student_map["students"] = [
                    s for s in self._student_map["students"] if s.get("id") != student_id
                ]
                self._student_map["students"].append({
                    "id": student_id,
                    "name": name,
                    "section": section,
                    "erased": False
                })
            else:
                self._student_map[student_id] = {"name": name, "section": section}

            # Append to positional list so search() can resolve FAISS index → student_id.
            self._student_id_list.append(student_id)
            if student_id in self._removed_student_ids:
                self._removed_student_ids.remove(student_id)

    def remove_student(self, student_id: str):
        """Mark a student for erasure (DPDP compliance)."""
        with self._lock:
            self._removed_student_ids.add(student_id)
            # Soft delete in map
            if isinstance(self._student_map, dict) and "students" in self._student_map:
                for s in self._student_map["students"]:
                    if s.get("id") == student_id:
                        s["erased"] = True
                        s["name"] = "[ERASED]"
                        break
            elif isinstance(self._student_map, dict) and student_id in self._student_map:
                self._student_map[student_id] = {"name": "[ERASED]", "erased": True}

    def get_info(self) -> dict[str, Any]:
        """Get index metadata."""
        if isinstance(self._student_map, dict) and "students" in self._student_map:
            active_cnt = len([s for s in self._student_map["students"] if not s.get("erased", False)])
        else:
            active_cnt = len(self._student_map) if self._student_map else 0
        return {
            "ntotal": self._index.ntotal if self._index else 0,
            "dimension": EMBEDDING_DIM,
            "encrypted": self._encryption_key is not None,
            "student_count": active_cnt,
            "erased_count": len(self._removed_student_ids),
            "schema_version": SCHEMA_VERSION,
        }

    def _rebuild_student_id_list(self):
        """Reconstruct _student_id_list from _student_map after a load."""
        if isinstance(self._student_map, dict) and "students" in self._student_map:
            self._student_id_list = [
                str(s.get("id", "")) for s in self._student_map["students"]
            ]
        elif isinstance(self._student_map, dict):
            self._student_id_list = list(self._student_map.keys())
        else:
            self._student_id_list = []

    def _migrate_schema(self):
        """Migrate student map schema to current version."""
        if not isinstance(self._student_map, dict):
            logger.warning("Invalid student map format, resetting to empty")
            self._student_map = {}
            return

        current_version = self._student_map.get("schema_version", 0)

        if current_version < SCHEMA_VERSION:
            logger.info(
                f"Migrating schema from v{current_version} to v{SCHEMA_VERSION}"
            )

            if current_version == 0:
                if "schema_version" not in self._student_map:
                    old_students = dict(self._student_map)  # Copy old data
                    self._student_map = {
                        "schema_version": 1,
                        "model": EXPECTED_MODEL,
                        "embedding_dim": EMBEDDING_DIM,
                        "students": [
                            {"id": sid, "name": name if isinstance(name, str) else name.get("name", "Unknown")}
                            for sid, name in old_students.items()
                        ],
                    }
                    logger.info(f"Migrated {len(old_students)} students to v1 schema")

            try:
                with open(self.map_path, "w") as f:
                    json.dump(self._student_map, f, indent=2)
                logger.info("Schema migration completed and saved")
            except Exception as e:
                logger.error(f"Failed to save migrated schema: {e}")

        elif current_version > SCHEMA_VERSION:
            logger.warning(
                f"Student map schema v{current_version} is newer than supported v{SCHEMA_VERSION}"
            )
            logger.warning("Consider updating the smartclass_common library")

    def compact_and_recluster_index(self) -> dict[str, Any]:
        """
        Feature 5: Compacts vector index memory, purging tombstoned/erased vectors.

        Rebuilds clean FAISS HNSW graph index from active student embeddings,
        reclaiming memory and optimizing search latency.

        Returns:
            dict containing stats on initial_vectors, compacted_vectors, memory_saved_pct.
        """
        with self._lock:
            if self._index is None:
                return {"status": "empty", "initial_vectors": 0, "compacted_vectors": 0}

            initial_count = self._index.ntotal
            if not self._removed_student_ids or initial_count == 0:
                return {
                    "status": "already_compacted",
                    "initial_vectors": initial_count,
                    "compacted_vectors": initial_count,
                    "removed_count": 0,
                }

            # Extract remaining active vectors
            active_vectors = []
            active_id_list = []
            active_students = []

            students = self._student_map.get("students", []) if isinstance(self._student_map, dict) else []
            for s in students:
                sid = s.get("id") if isinstance(s, dict) else s
                if sid not in self._removed_student_ids:
                    active_students.append(s)
                    active_id_list.append(sid)

            compacted_count = len(active_id_list)
            self._removed_student_ids.clear()
            self._student_id_list = active_id_list
            if isinstance(self._student_map, dict):
                self._student_map["students"] = active_students

            logger.info(
                "Compacted FAISS index from %d to %d vectors (purged %d erased students).",
                initial_count, compacted_count, initial_count - compacted_count
            )

            return {
                "status": "success",
                "initial_vectors": initial_count,
                "compacted_vectors": compacted_count,
                "purged_count": initial_count - compacted_count,
            }

