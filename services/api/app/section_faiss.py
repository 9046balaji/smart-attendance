"""
Section-scoped FAISS Index Management

Implements section-specific face recognition indices to ensure
attendance is only marked for students within the current section.
"""

import hashlib
import json
import os
import struct
import threading
from pathlib import Path
from typing import Optional

import faiss
import numpy as np
import logging

logger = logging.getLogger(__name__)

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_ROOT / "data"
SECTION_INDEX_DIR = DATA_DIR / "section_indices"

# Thread lock for FAISS operations
_faiss_lock = threading.Lock()


def _get_section_index_path(section_id: str) -> Path:
    """Get the FAISS index path for a section."""
    # Sanitize section_id to create valid filename
    sanitized = section_id.replace("/", "_").replace("\\", "_")
    return SECTION_INDEX_DIR / f"section_{sanitized}_index.bin"


def _get_section_map_path(section_id: str) -> Path:
    """Get the student map path for a section."""
    sanitized = section_id.replace("/", "_").replace("\\", "_")
    return SECTION_INDEX_DIR / f"section_{sanitized}_map.json"


def _ensure_section_dir():
    """Ensure section index directory exists."""
    SECTION_INDEX_DIR.mkdir(parents=True, exist_ok=True)


def _stable_int_id(student_id: str) -> int:
    """Generate a stable positive integer ID from a student_id string."""
    digest = hashlib.sha256(student_id.encode("utf-8")).digest()
    int_id = struct.unpack(">Q", digest[:8])[0] & 0x7FFFFFFFFFFFFFFF
    return int_id


def _load_section_student_map(section_id: str) -> list[dict]:
    """Load student map for a section."""
    map_path = _get_section_map_path(section_id)
    if not map_path.exists():
        return []
    with open(map_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_section_student_map(section_id: str, smap: list[dict]) -> None:
    """Save student map for a section."""
    _ensure_section_dir()
    map_path = _get_section_map_path(section_id)
    tmp_path = map_path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(smap, f, indent=2, ensure_ascii=False)
    os.replace(str(tmp_path), str(map_path))


def _save_section_faiss_index(section_id: str, index: faiss.Index) -> None:
    """Save FAISS index for a section."""
    _ensure_section_dir()
    index_path = _get_section_index_path(section_id)
    tmp_path = str(index_path) + ".tmp"
    faiss.write_index(index, tmp_path)
    os.replace(tmp_path, str(index_path))


def add_to_section_faiss(section_id: str, student_id: str, student_name: str, embedding: np.ndarray) -> bool:
    """
    Add a student embedding to a section-specific FAISS index.
    
    Args:
        section_id: Section identifier (e.g., "CSE-A", "BIOTECH-B")
        student_id: Student registration number
        student_name: Student display name
        embedding: 512-dim float32 L2-normalized vector
        
    Returns:
        True if successful, False otherwise
    """
    with _faiss_lock:
        try:
            index_path = _get_section_index_path(section_id)
            
            # Load or create section index
            if index_path.exists():
                index = faiss.read_index(str(index_path))
            else:
                index = faiss.IndexFlatIP(512)
            
            # Load student map
            smap = _load_section_student_map(section_id)
            
            # Add embedding to flat index
            vec = embedding.astype(np.float32).reshape(1, 512)
            faiss.normalize_L2(vec)
            index.add(vec)
            
            # Append to student map
            smap.append({
                "id": student_id,
                "name": student_name,
            })
            
            # Save updates
            _save_section_faiss_index(section_id, index)
            _save_section_student_map(section_id, smap)
            
            logger.info(
                "Section FAISS: added %s to section %s at position %d (total: %d)",
                student_id, section_id, index.ntotal - 1, index.ntotal
            )
            return True
            
        except Exception as e:
            logger.error("Failed to add to section FAISS for %s in section %s: %s", 
                        student_id, section_id, e)
            return False


def search_in_section(section_id: str, embedding: np.ndarray, top_k: int = 5) -> list[dict]:
    """
    Search for a student in a section-specific FAISS index.
    
    Args:
        section_id: Section identifier
        embedding: 512-dim float32 L2-normalized query vector
        top_k: Number of results to return
        
    Returns:
        List of {student_id, student_name, distance} dicts
    """
    with _faiss_lock:
        try:
            index_path = _get_section_index_path(section_id)
            if not index_path.exists():
                return []
            
            index = faiss.read_index(str(index_path))
            smap = _load_section_student_map(section_id)
            
            # Search
            vec = embedding.astype(np.float32).reshape(1, 512)
            faiss.normalize_L2(vec)
            distances, indices = index.search(vec, min(top_k, index.ntotal))
            
            results = []
            for i in range(len(indices[0])):
                idx = int(indices[0][i])
                if idx < len(smap):
                    results.append({
                        "student_id": smap[idx]["id"],
                        "student_name": smap[idx]["name"],
                        "distance": float(distances[0][i]),
                        "rank": i + 1,
                    })
            
            return results
            
        except Exception as e:
            logger.error("Failed to search section FAISS for %s: %s", section_id, e)
            return []


def get_section_student_count(section_id: str) -> int:
    """Get the number of students enrolled in a section."""
    with _faiss_lock:
        try:
            smap = _load_section_student_map(section_id)
            return len(smap)
        except Exception:
            return 0


def get_section_student_names(section_id: str) -> list[str]:
    """Get all student names in a section."""
    with _faiss_lock:
        try:
            smap = _load_section_student_map(section_id)
            return [s["name"] for s in smap]
        except Exception:
            return []


def section_exists(section_id: str) -> bool:
    """Check if a section index exists."""
    return _get_section_index_path(section_id).exists()


def delete_section_index(section_id: str) -> bool:
    """Delete a section index and its student map."""
    with _faiss_lock:
        try:
            index_path = _get_section_index_path(section_id)
            map_path = _get_section_map_path(section_id)
            
            if index_path.exists():
                os.remove(index_path)
            if map_path.exists():
                os.remove(map_path)
                
            logger.info("Deleted section index for %s", section_id)
            return True
        except Exception as e:
            logger.error("Failed to delete section index for %s: %s", section_id, e)
            return False
