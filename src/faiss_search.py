# /opt/smartclass/src/faiss_search.py
"""
faiss_search.py — FAISS Embedding Index Search
SmartClass Attendance v2.0 — Edge Node

Ref: imp.md §2 — FAISS holds the 15k embedding vectors (512-dim float32)
     01_VERIFICATION_REPORT.md — cosine threshold 0.65 recommended
     02_IMPLEMENTATION_ROADMAP.md Phase 0 — data/faiss_index.bin + student_map.json
     03_PERFORMANCE_UPGRADE_PLAN.md — FAISS search latency target <5ms for 15k vectors

New file replacing: simple cosine list (.npy) from original repo's add_persons.py
"""

import json
import logging
import os
import threading
from dataclasses import dataclass
from typing import Optional

import faiss
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    student_id: str
    student_name: str
    cosine_similarity: float   # 0.0 → 1.0 (1.0 = perfect match)
    matched: bool              # True if above threshold


class FAISSIndex:
    """
    Thread-safe FAISS flat cosine index over 512-dim MobileFaceNet embeddings.

    For 15,000 enrolled students the full Flat index is only ~30 MB in RAM
    and searches in <5 ms — no IVF approximation needed.
    Ref: 02_IMPLEMENTATION_ROADMAP.md §Performance Targets (Phase 0)

    The index + student_map are pushed by the central server's sync_faiss.sh
    script and hot-reloaded here without restarting the pipeline.
    """

    def __init__(self, index_path: str, student_map_path: str,
                 cosine_threshold: float = 0.65):
        self._index_path       = index_path
        self._student_map_path = student_map_path
        self._threshold        = cosine_threshold
        self._lock             = threading.RLock()

        self._index: Optional[faiss.Index] = None
        self._student_ids:   list[str] = []
        self._student_names: list[str] = []
        self._removed_student_ids: set[str] = set()

        if os.path.exists(index_path) and os.path.exists(student_map_path):
            self.load()
        else:
            logger.warning("FAISS index not found at %s — starting empty.", index_path)

    # ── Public API ────────────────────────────────────────────────────────────

    def search(self, embedding: np.ndarray, top_k: int = 1) -> SearchResult:
        """
        Find the closest student embedding using inner-product (cosine) similarity.

        Args:
            embedding: float32 unit-norm vector, shape (512,)
            top_k: number of candidates to retrieve (default 1)

        Returns:
            SearchResult with student identity and similarity score.
        """
        with self._lock:
            if self._index is None or self._index.ntotal == 0:
                return SearchResult("", "", 0.0, False)

            query = embedding.astype(np.float32).reshape(1, -1)
            faiss.normalize_L2(query)          # ensure unit norm

            distances, indices = self._index.search(query, top_k)
            dist  = float(distances[0][0])     # inner product = cosine similarity for L2-normalized
            idx   = int(indices[0][0])

            if idx < 0 or idx >= len(self._student_ids):
                return SearchResult("", "", dist, False)

            if self._student_ids[idx] in self._removed_student_ids:
                return SearchResult("", "", 0.0, False)

            return SearchResult(
                student_id=self._student_ids[idx],
                student_name=self._student_names[idx],
                cosine_similarity=dist,
                matched=dist >= self._threshold,
            )

    def load(self) -> None:
        """Load / reload index and student map from disk (hot-reload safe)."""
        with self._lock:
            try:
                index = faiss.read_index(self._index_path)
                with open(self._student_map_path, "r", encoding="utf-8") as f:
                    smap = json.load(f)           # list of {"id": "...", "name": "..."}

                self._index        = index
                self._student_ids  = [s["id"]   for s in smap]
                self._student_names = [s["name"] for s in smap]
                self._removed_student_ids &= set(self._student_ids)
                logger.info("FAISS index loaded: %d vectors, threshold=%.2f",
                            index.ntotal, self._threshold)
            except Exception as exc:
                logger.error("Failed to load FAISS index: %s", exc)

    def build_from_embeddings(self,
                              embeddings: np.ndarray,
                              student_ids: list[str],
                              student_names: list[str]) -> None:
        """
        Build a new Flat inner-product index and write to disk.
        Called by enrollment pipeline / sync script.

        Args:
            embeddings:    float32 array shape (N, 512), unit-norm
            student_ids:   list of N student ID strings
            student_names: list of N student name strings
        """
        assert len(embeddings) == len(student_ids) == len(student_names)
        dim = embeddings.shape[1]

        with self._lock:
            index = faiss.IndexFlatIP(dim)       # Inner Product = cosine for L2-normalized
            vecs  = embeddings.astype(np.float32)
            faiss.normalize_L2(vecs)
            index.add(vecs)

            faiss.write_index(index, self._index_path)
            smap = [{"id": sid, "name": sname}
                    for sid, sname in zip(student_ids, student_names)]
            with open(self._student_map_path, "w", encoding="utf-8") as f:
                json.dump(smap, f, ensure_ascii=False, indent=2)

            self._index        = index
            self._student_ids  = list(student_ids)
            self._student_names = list(student_names)
            self._removed_student_ids &= set(self._student_ids)
            logger.info("FAISS index built: %d vectors → %s", index.ntotal, self._index_path)

    def remove_student(self, student_id: str) -> bool:
        """
        Right to erasure: mark one student as removed in-memory.

        Note: removing from persisted .faiss/.json requires a full rebuild.
        """
        with self._lock:
            if student_id not in self._student_ids:
                return False
            self._removed_student_ids.add(student_id)
            logger.info("FAISS erase request applied for student_id=%s", student_id)
            return True

    def is_enrolled(self, student_id: str) -> bool:
        """Return True if the student is present in index and not removed."""
        with self._lock:
            return student_id in self._student_ids and student_id not in self._removed_student_ids

    @property
    def total_enrolled(self) -> int:
        with self._lock:
            return self._index.ntotal if self._index else 0
