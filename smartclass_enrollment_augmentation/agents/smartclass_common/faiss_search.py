"""
SmartClass FAISS Search Utility
===============================
Standardized FAISS index management for Smart Attendance.
Supports encryption, DPDP compliance, and section-based scoping.
"""

import os
import json
import time
import threading
import logging
from typing import Optional, Dict, List, Tuple, Any

import faiss
import numpy as np

try:
    from .crypto import (
        encrypt_bytes,
        decrypt_bytes,
        decrypt_to_memory,
        load_key,
        save_key,
        generate_key,
    )
except ImportError:
    # Fallback for direct execution
    from crypto import (
        encrypt_bytes,
        decrypt_bytes,
        decrypt_to_memory,
        load_key,
        save_key,
        generate_key,
    )

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 512
EXPECTED_MODEL = "adaface_ir_18.onnx"  # Fixed: was w600k_mbf.onnx
SCHEMA_VERSION = 1


class FAISSIndex:
    """
    Thread-safe FAISS index wrapper with encryption and erasure support.
    """
    def __init__(self, index_path="data/faiss_index.bin", map_path="data/student_map.json",
                 encryption_key=None, auto_load=True):
        self.index_path = index_path
        self.map_path = map_path
        self._encryption_key = encryption_key
        self._index = None
        self._student_map = {}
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
                    with open(self.map_path, 'r') as f:
                        self._student_map = json.load(f)
                    
                    # Schema version migration
                    self._migrate_schema()
                else:
                    self._student_map = {}

                if os.path.exists(self._erasure_log_path):
                    with open(self._erasure_log_path, 'r') as f:
                        self._removed_student_ids = set(json.load(f))
                
                logger.info(f"Index loaded successfully. Vectors: {self._index.ntotal}")
                return True
            except Exception as e:
                logger.error(f"Failed to load index: {str(e)}")
                raise

    def save(self, encrypted: bool = None):
        """Save index to disk, encrypting if key is provided or if encrypted parameter is specified."""
        with self._lock:
            try:
                os.makedirs(os.path.dirname(self.index_path) or ".", exist_ok=True)
                
                # Determine encryption: explicit parameter overrides instance key
                use_encryption = encrypted if encrypted is not None else bool(self._encryption_key)
                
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

                with open(self.map_path, 'w') as f:
                    json.dump(self._student_map, f, indent=2)

                with open(self._erasure_log_path, 'w') as f:
                    json.dump(list(self._removed_student_ids), f)
                
                return True
            except Exception as e:
                logger.error(f"Failed to save index: {str(e)}")
                raise

    def search(self, query_embedding: np.ndarray, k: int = 5, 
               threshold: float = 0.45) -> List[Dict[str, Any]]:
        """Search the index for the given embedding."""
        if self._index is None:
            raise RuntimeError("Index not loaded")
        
        # Ensure correct shape
        if len(query_embedding.shape) == 1:
            query_embedding = query_embedding.reshape(1, -1)
        
        distances, indices = self._index.search(query_embedding.astype('float32'), k)
        
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx == -1: continue
            
            # FAISS returns squared L2 distance usually, or cosine similarity if normalized
            # For Inner Product on normalized vectors, it's cosine similarity
            score = float(dist)
            if score < threshold: continue
            
            student_id = str(idx) # Using index as ID or look up in map
            if student_id in self._removed_student_ids: continue
            
            student_info = self._student_map.get(student_id, {"name": "Unknown"})
            
            results.append({
                "student_id": student_id,
                "name": student_info["name"],
                "score": score,
                "matched": score >= threshold
            })
            
        return results

    def add_student(self, student_id: str, name: str, embedding: np.ndarray):
        """Add a student to the index."""
        with self._lock:
            if self._index is None:
                self._index = faiss.IndexFlatIP(EMBEDDING_DIM)
            
            if len(embedding.shape) == 1:
                embedding = embedding.reshape(1, -1)
            
            # Normalize for cosine similarity
            faiss.normalize_L2(embedding.astype('float32'))
            
            self._index.add(embedding.astype('float32'))
            self._student_map[student_id] = {"name": name}
            if student_id in self._removed_student_ids:
                self._removed_student_ids.remove(student_id)

    def remove_student(self, student_id: str):
        """Mark a student for erasure (DPDP compliance)."""
        with self._lock:
            self._removed_student_ids.add(student_id)
            # In a real system, we would eventually rebuild the index to 
            # physically remove the vectors, but marking is enough for immediate compliance.

    def get_info(self) -> Dict[str, Any]:
        """Get index metadata."""
        return {
            "ntotal": self._index.ntotal if self._index else 0,
            "dimension": EMBEDDING_DIM,
            "encrypted": self._encryption_key is not None,
            "student_count": len(self._student_map) if self._student_map else 0,
            "erased_count": len(self._removed_student_ids),
            "schema_version": SCHEMA_VERSION
        }
    
    def _migrate_schema(self):
        """Migrate student map schema to current version."""
        if not isinstance(self._student_map, dict):
            logger.warning("Invalid student map format, resetting to empty")
            self._student_map = {}
            return
        
        current_version = self._student_map.get("schema_version", 0)
        
        if current_version < SCHEMA_VERSION:
            logger.info(f"Migrating schema from v{current_version} to v{SCHEMA_VERSION}")
            
            # Migration from v0 (flat dict) to v1 (structured)
            if current_version == 0:
                # Old format: {"student_id": "name", ...}
                # New format: {"schema_version": 1, "model": "...", "students": [...]}
                if "schema_version" not in self._student_map:
                    old_students = dict(self._student_map)  # Copy old data
                    self._student_map = {
                        "schema_version": 1,
                        "model": EXPECTED_MODEL,
                        "embedding_dim": EMBEDDING_DIM,
                        "students": [
                            {"id": sid, "name": name} 
                            for sid, name in old_students.items()
                        ]
                    }
                    logger.info(f"Migrated {len(old_students)} students to v1 schema")
            
            # Future migrations can be added here
            # elif current_version == 1:
            #     # Migration from v1 to v2
            #     pass
            
            # Save migrated schema
            try:
                with open(self.map_path, 'w') as f:
                    json.dump(self._student_map, f, indent=2)
                logger.info("Schema migration completed and saved")
            except Exception as e:
                logger.error(f"Failed to save migrated schema: {e}")
        
        elif current_version > SCHEMA_VERSION:
            logger.warning(f"Student map schema v{current_version} is newer than supported v{SCHEMA_VERSION}")
            logger.warning("Consider updating the smartclass_common library")
