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
import time
from dataclasses import dataclass

import faiss
import numpy as np

from src.core.crypto import decrypt_to_memory

logger = logging.getLogger(__name__)


def _default_key_path() -> str:
    shm_path = "/dev/shm/faiss.key"
    if os.path.exists(shm_path):
        return shm_path
    return "data/faiss.key.tmp"


@dataclass
class SearchResult:
    student_id: str
    student_name: str
    roll_number: str
    branch: str
    section: str
    cosine_similarity: float  # 0.0 → 1.0 (1.0 = perfect match)
    confidence: float  # Normalized confidence derived from cosine distance
    matched: bool  # True if above threshold


@dataclass
class SearchCandidate:
    student_id: str
    student_name: str
    cosine_similarity: float
    confidence: float
    matched: bool


@dataclass
class BatchSearchResult:
    candidates: list[SearchCandidate]


class FAISSIndex:
    """
    Thread-safe FAISS flat cosine index over 512-dim MobileFaceNet embeddings.

    For 15,000 enrolled students the full Flat index is only ~30 MB in RAM
    and searches in <5 ms — no IVF approximation needed.
    Ref: 02_IMPLEMENTATION_ROADMAP.md §Performance Targets (Phase 0)

    The index + student_map are pushed by the central server's sync_faiss.sh
    script and hot-reloaded here without restarting the pipeline.
    """

    # X-2 fix: erasure log filename derived from the index path.
    # Persists _removed_student_ids across restarts so DPDP erasure requests survive crashes.
    @staticmethod
    def _erasure_log_path(index_path: str) -> str:
        base = os.path.splitext(index_path)[0]
        return base + "_erasure_log.json"

    def _load_erasure_log(self) -> set[str]:
        """Load persisted erasure log from disk. Returns empty set on any error."""
        path = self._erasure_log_path(self._index_path)
        if not os.path.exists(path):
            return set()
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return set(data)
            return set(data.get("removed_ids", []))
        except Exception as exc:
            logger.warning("Failed to load erasure log from %s: %s", path, exc)
            return set()

    def _save_erasure_log(self) -> None:
        """Atomically write erasure log to disk. Must be called under self._lock."""
        path = self._erasure_log_path(self._index_path)
        tmp = path + ".tmp"
        try:
            payload = {
                "removed_ids": sorted(self._removed_student_ids),
                "updated_at": time.time(),
                "count": len(self._removed_student_ids),
            }
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            os.replace(tmp, path)
            logger.info(
                "Erasure log persisted: %d IDs at %s",
                len(self._removed_student_ids),
                path,
            )
        except Exception as exc:
            logger.error("Failed to persist erasure log to %s: %s", path, exc)

    def __init__(
        self,
        index_path: str,
        student_map_path: str,
        cosine_threshold: float = 0.65,
        expected_model: str | None = None,
        expected_embedding_dim: int | None = None,
    ):
        self._index_path = index_path
        self._student_map_path = student_map_path
        self._threshold = cosine_threshold
        self._expected_model = expected_model
        self._expected_dim = (
            int(expected_embedding_dim) if expected_embedding_dim else None
        )
        # Guard hardening: expected_model / expected_embedding_dim are the only
        # defence against a candidate index built by the wrong model or with the
        # wrong dimensionality silently replacing a good one during a hot-swap
        # (verified: a glintr100-built index matches this bundle's students at
        # cos ~0.12 and returns the wrong identity). They are kept optional so
        # legitimate empty-index construction (tests, cold start) still works,
        # but their absence disables validation, so warn loudly rather than fail
        # silently. Production (main_pipeline) always passes both.
        if self._expected_model is None or self._expected_dim is None:
            logger.warning(
                "FAISSIndex constructed WITHOUT %s%s%s — candidate hot-swap "
                "validation is DISABLED. A wrong-model or wrong-dimension index "
                "could replace the active one unchecked. Pass expected_model and "
                "expected_embedding_dim to enable the guard. (index_path=%s)",
                "expected_model" if self._expected_model is None else "",
                " and " if self._expected_model is None and self._expected_dim is None else "",
                "expected_embedding_dim" if self._expected_dim is None else "",
                index_path,
            )
        self._lock = threading.RLock()
        self._key_path = os.getenv("FAISS_KEY_PATH", _default_key_path())

        self._index: faiss.Index | None = None
        self._student_ids: list[str] = []
        self._student_names: list[str] = []
        self._student_roll_numbers: list[str] = []
        self._student_branches: list[str] = []
        self._student_sections: list[str] = []
        # X-2 fix: load persisted erasure log at startup so DPDP erasure survives restarts
        self._removed_student_ids: set[str] = self._load_erasure_log()
        if self._removed_student_ids:
            logger.info(
                "Loaded %d persisted erasure IDs from log",
                len(self._removed_student_ids),
            )
        self._section_index: faiss.Index | None = None
        self._section_student_ids: list[str] = []
        self._section_student_names: list[str] = []
        self._section_student_roll_numbers: list[str] = []
        self._section_student_branches: list[str] = []
        self._section_student_sections: list[str] = []

        # Phase 3: far-distance (classroom-captured) index for distribution-gap bridging
        self._far_index: faiss.Index | None = None
        self._far_student_ids: list[str] = []
        self._far_student_names: list[str] = []
        self._far_student_roll_numbers: list[str] = []
        self._far_student_branches: list[str] = []
        self._far_student_sections: list[str] = []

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
                return SearchResult("", "", "", "", "", 0.0, 0.0, False)

            query = embedding.astype(np.float32).reshape(1, -1)
            faiss.normalize_L2(query)  # ensure unit norm

            # Try section-scoped index first when loaded; fallback to global.
            if self._section_index is not None and self._section_index.ntotal > 0:
                scoped_result = self._search_single_index(
                    self._section_index,
                    self._section_student_ids,
                    self._section_student_names,
                    self._section_student_roll_numbers,
                    self._section_student_branches,
                    self._section_student_sections,
                    query,
                    top_k,
                )
                if scoped_result.matched:
                    return scoped_result

            portrait_result = self._search_single_index(
                self._index,
                self._student_ids,
                self._student_names,
                self._student_roll_numbers,
                self._student_branches,
                self._student_sections,
                query,
                top_k,
            )
            if portrait_result.matched:
                return portrait_result

            # Phase 3: far-distance index fallback — bridges portrait→classroom gap
            if self._far_index is not None and self._far_index.ntotal > 0:
                far_result = self._search_single_index(
                    self._far_index,
                    self._far_student_ids,
                    self._far_student_names,
                    self._far_student_roll_numbers,
                    self._far_student_branches,
                    self._far_student_sections,
                    query,
                    top_k,
                )
                if far_result.matched:
                    logger.debug(
                        "Far-distance index resolved borderline: %s (sim=%.3f)",
                        far_result.student_id,
                        far_result.cosine_similarity,
                    )
                    return far_result

            return portrait_result

    def _search_single_index(
        self,
        index: faiss.Index,
        student_ids: list[str],
        student_names: list[str],
        student_roll_numbers: list[str],
        student_branches: list[str],
        student_sections: list[str],
        query: np.ndarray,
        top_k: int,
    ) -> SearchResult:
        internal_k = min(max(top_k * 5, 10), index.ntotal)
        if internal_k <= 0:
            return SearchResult("", "", "", "", "", 0.0, 0.0, False)

        distances, indices = index.search(query, internal_k)

        for rank in range(internal_k):
            dist = float(distances[0][rank])
            idx = int(indices[0][rank])

            if idx < 0 or idx >= len(student_ids):
                continue

            sid = student_ids[idx]
            if sid in self._removed_student_ids:
                continue

            confidence = self._similarity_to_confidence(dist)
            return SearchResult(
                student_id=sid,
                student_name=student_names[idx],
                roll_number=student_roll_numbers[idx],
                branch=student_branches[idx],
                section=student_sections[idx],
                cosine_similarity=dist,
                confidence=confidence,
                matched=dist >= self._threshold,
            )

        return SearchResult("", "", "", "", "", 0.0, 0.0, False)

    def search_batch(
        self, embeddings: np.ndarray, top_k: int = 2
    ) -> list[BatchSearchResult]:
        """
        Batch FAISS search for multiple embeddings.

        Args:
            embeddings: float32 array shape (N, 512)
            top_k: number of candidates to retrieve for each query

        Returns:
            List of BatchSearchResult, one per input query.
        """
        with self._lock:
            if self._index is None or self._index.ntotal == 0:
                return [
                    BatchSearchResult(candidates=[])
                    for _ in range(len(embeddings) if embeddings is not None else 0)
                ]

            if embeddings is None or embeddings.size == 0:
                return []

            queries = embeddings.astype(np.float32)
            if queries.ndim == 1:
                queries = queries.reshape(1, -1)
            faiss.normalize_L2(queries)

            top_k = max(1, int(top_k))
            if self._section_index is not None and self._section_index.ntotal > 0:
                scoped = self._run_batch_search(
                    self._section_index,
                    self._section_student_ids,
                    self._section_student_names,
                    queries,
                    top_k,
                )
                global_results = self._run_batch_search(
                    self._index,
                    self._student_ids,
                    self._student_names,
                    queries,
                    top_k,
                )

                merged: list[BatchSearchResult] = []
                for scoped_row, global_row in zip(scoped, global_results, strict=False):
                    if not scoped_row.candidates:
                        merged.append(global_row)
                        continue
                    if scoped_row.candidates[0].cosine_similarity < self._threshold:
                        merged.append(global_row)
                        continue
                    merged.append(scoped_row)
                return merged

            return self._run_batch_search(
                self._index,
                self._student_ids,
                self._student_names,
                queries,
                top_k,
            )

    def _run_batch_search(
        self,
        index: faiss.Index,
        student_ids: list[str],
        student_names: list[str],
        queries: np.ndarray,
        top_k: int,
    ) -> list[BatchSearchResult]:
        # For multi-variant indices, search more broadly to find distinct students.
        # If index has many embeddings per student, we need a larger search window.
        unique_students = len(set(student_ids))
        total_entries = len(student_ids)
        avg_per_student = total_entries / max(unique_students, 1)
        # Search deep enough to find top_k distinct students
        internal_top_k = min(int(top_k * max(avg_per_student, 1) * 2), index.ntotal)
        internal_top_k = max(internal_top_k, top_k)

        distances, indices = index.search(queries, internal_top_k)

        all_results: list[BatchSearchResult] = []
        for row_idx in range(queries.shape[0]):
            # Deduplicate by student ID — keep best (first encountered) per student
            seen_ids: dict[str, SearchCandidate] = {}
            for rank in range(internal_top_k):
                idx = int(indices[row_idx][rank])
                score = float(distances[row_idx][rank])

                if idx < 0 or idx >= len(student_ids):
                    continue

                sid = student_ids[idx]
                if sid in self._removed_student_ids:
                    continue

                # Keep the best score for each unique student
                if sid not in seen_ids:
                    seen_ids[sid] = SearchCandidate(
                        student_id=sid,
                        student_name=student_names[idx],
                        cosine_similarity=score,
                        confidence=self._similarity_to_confidence(score),
                        matched=score >= self._threshold,
                    )

                if len(seen_ids) >= top_k:
                    break

            candidates = list(seen_ids.values())
            all_results.append(BatchSearchResult(candidates=candidates))
        return all_results

    @staticmethod
    def _similarity_to_confidence(similarity: float) -> float:
        """Convert cosine similarity to normalized confidence via cosine distance."""
        cosine_distance = max(0.0, 1.0 - float(similarity))
        return 1.0 / (1.0 + cosine_distance)

    def load_far_distance_index(self, index_path: str, map_path: str) -> None:
        """Load a secondary FAISS index built from classroom-distance enrollment photos.

        Phase 3: bridges the portrait-vs-classroom distribution gap.  When the portrait
        portrait index gives a borderline / no-match, ``search()`` automatically falls
        back to this index before returning the portrait result.

        Build this index with ``scripts/rebuild_dual_faiss.py``.
        """
        with self._lock:
            if not os.path.exists(index_path) or not os.path.exists(map_path):
                logger.warning(
                    "Far-distance FAISS index not found at %s — skipping.", index_path
                )
                return
            try:
                raw_idx, smap = self._read_index_and_map(index_path, map_path)
                normalized = self._normalize_student_map(smap, int(raw_idx.d))
                self._far_index = raw_idx
                self._far_student_ids = [s["id"] for s in normalized]
                self._far_student_names = [s.get("name", s["id"]) for s in normalized]
                self._far_student_roll_numbers = [
                    s.get("roll_number", "") for s in normalized
                ]
                self._far_student_branches = [
                    s.get("branch", s.get("department", "")) for s in normalized
                ]
                self._far_student_sections = [s.get("section", "") for s in normalized]
                logger.info(
                    "Far-distance FAISS loaded: %d vectors, source=%s",
                    raw_idx.ntotal,
                    index_path,
                )
            except Exception as exc:
                logger.error("Failed to load far-distance FAISS: %s", exc)
                self._far_index = None

    def load_section_scope(
        self, section_index_path: str, section_student_map_path: str
    ) -> None:
        """Load a section-scoped index; global index remains as fallback."""
        try:
            section_index, smap = self._read_index_and_map(
                section_index_path, section_student_map_path
            )
            normalized = self._normalize_student_map(smap, int(section_index.d))
            sec_ids = [s["id"] for s in normalized]
            sec_names = [s.get("name", s["id"]) for s in normalized]
            sec_rolls = [s.get("roll_number", "") for s in normalized]
            sec_branches = [
                s.get("branch", s.get("department", "")) for s in normalized
            ]
            sec_sections = [s.get("section", "") for s in normalized]
            if int(section_index.ntotal) != len(sec_ids):
                raise ValueError(
                    f"section index/map mismatch: ntotal={section_index.ntotal} map={len(sec_ids)}"
                )

            with self._lock:
                self._section_index = section_index
                self._section_student_ids = sec_ids
                self._section_student_names = sec_names
                self._section_student_roll_numbers = sec_rolls
                self._section_student_branches = sec_branches
                self._section_student_sections = sec_sections

            logger.info(
                "Loaded section-scoped FAISS index: %d vectors", section_index.ntotal
            )
        except Exception as exc:
            logger.error("Failed to load section-scoped FAISS index: %s", exc)

    def load(
        self,
        candidate_index_path: str | None = None,
        candidate_student_map_path: str | None = None,
    ) -> None:
        """
        Load / reload index and student map from disk using candidate-first swap.

        A/B semantics:
        - If `<path>.new` exists, prefer it as the candidate source.
        - Parse and validate candidate fully BEFORE acquiring lock.
        - Hold lock only for in-memory pointer swap.
        """
        index_path = candidate_index_path or self._pick_candidate_path(self._index_path)
        map_path = candidate_student_map_path or self._pick_candidate_path(
            self._student_map_path
        )

        try:
            # Read candidate artifacts outside lock to minimize contention.
            new_index, smap = self._read_index_and_map(index_path, map_path)

            normalized = self._normalize_student_map(smap, int(new_index.d))
            candidate_ids = [s["id"] for s in normalized]
            candidate_names = [s.get("name", s["id"]) for s in normalized]
            candidate_roll_numbers = [s.get("roll_number", "") for s in normalized]
            candidate_branches = [
                s.get("branch", s.get("department", "")) for s in normalized
            ]
            candidate_sections = [s.get("section", "") for s in normalized]

            if int(new_index.ntotal) != len(candidate_ids):
                raise ValueError(
                    f"index/map mismatch: ntotal={new_index.ntotal} map={len(candidate_ids)}"
                )

            with self._lock:
                old_index = self._index
                self._index = new_index
                self._student_ids = candidate_ids
                self._student_names = candidate_names
                self._student_roll_numbers = candidate_roll_numbers
                self._student_branches = candidate_branches
                self._student_sections = candidate_sections
                self._removed_student_ids &= set(self._student_ids)

            # Old index is eligible for safe GC after pointer swap.
            del old_index
            logger.info(
                "FAISS index swapped atomically: %d vectors, threshold=%.2f, source=%s",
                new_index.ntotal,
                self._threshold,
                index_path,
            )
        except Exception as exc:
            logger.error(
                "Failed to load FAISS candidate index (%s, %s): %s",
                index_path,
                map_path,
                exc,
            )

    def _normalize_student_map(self, raw_map, index_dim: int) -> list[dict]:
        """
        Accept either legacy list maps or versioned envelope maps.

        Envelope format:
          {
            "schema_version": 1,
            "model": "w600k_mbf.onnx",
            "embedding_dim": 512,
            "students": [{"id": "..."}, ...]
          }
        """
        if isinstance(raw_map, list):
            return raw_map

        if not isinstance(raw_map, dict):
            raise ValueError("student_map must be a JSON list or envelope object")

        schema_version = int(raw_map.get("schema_version", 0))
        if schema_version < 1:
            raise ValueError("student_map envelope missing schema_version >= 1")

        model_name = str(raw_map.get("model", "")).strip()
        embedding_dim = int(raw_map.get("embedding_dim", 0) or 0)
        students = raw_map.get("students")

        if not isinstance(students, list):
            raise ValueError("student_map envelope requires students[] list")
        if embedding_dim <= 0:
            raise ValueError("student_map envelope requires embedding_dim > 0")
        if embedding_dim != int(index_dim):
            raise ValueError(
                f"FAISS dim mismatch: index={index_dim} map={embedding_dim}"
            )
        if self._expected_dim and embedding_dim != self._expected_dim:
            raise ValueError(
                f"Embedding dim mismatch: expected={self._expected_dim} got={embedding_dim}"
            )
        if (
            self._expected_model
            and model_name
            and self._expected_model not in model_name
        ):
            raise ValueError(
                f"Model mismatch: expected contains '{self._expected_model}', got '{model_name}'"
            )

        # Unroll V2 schema if necessary
        if schema_version >= 2 and students and "embedding_indices" in students[0]:
            max_idx = -1
            for s in students:
                for idx in s.get("embedding_indices", []):
                    max_idx = max(max_idx, idx)
            
            if max_idx >= 0:
                unrolled = [None] * (max_idx + 1)
                for s in students:
                    for idx in s.get("embedding_indices", []):
                        unrolled[idx] = s
                
                # Check for gaps and fill with dummy data to avoid None exceptions
                for i in range(len(unrolled)):
                    if unrolled[i] is None:
                        unrolled[i] = {"id": f"UNKNOWN_GAP_{i}", "name": "Unknown Gap"}
                        
                students = unrolled

        return students

    def _read_index_and_map(
        self, index_path: str, map_path: str
    ) -> tuple[faiss.Index, list[dict]]:
        """
        Read index and student map from either plaintext or encrypted artifacts.

        Encrypted mode expects nonce-prefixed AES-GCM payloads (*.enc), and decrypts
        entirely in RAM before deserialization.
        """
        if index_path.endswith(".enc") or map_path.endswith(".enc"):
            if (
                os.path.exists(index_path)
                and os.path.exists(map_path)
                and os.path.exists(self._key_path)
            ):
                with open(self._key_path, "rb") as f:
                    aes_key = f.read()

                index_bytes = decrypt_to_memory(index_path, aes_key)
                index_arr = np.frombuffer(index_bytes, dtype=np.uint8)
                index = faiss.deserialize_index(index_arr)

                map_bytes = decrypt_to_memory(map_path, aes_key)
                smap = json.loads(map_bytes.decode("utf-8"))
                return index, smap

            # Issue #3: Do NOT silently fallback to plaintext if encryption was requested.
            # If the user explicitly provided .enc paths, missing keys/files is a fatal security error.
            raise FileNotFoundError(
                f"Encrypted artifacts or key missing: index={index_path}, map={map_path}, key={self._key_path}"
            )

        index = faiss.read_index(index_path)
        with open(map_path, encoding="utf-8") as f:
            smap = json.load(f)
        return index, smap

    @staticmethod
    def _pick_candidate_path(base_path: str) -> str:
        """
        Prefer `<base>.new` candidate file when present, else use active path.

        This `.new` suffix is an A/B deployment naming convention. It allows
        the sync script to push a new index/map to the edge node without
        overwriting the actively loaded file, ensuring atomic swaps and
        preventing file corruption during active FAISS searches.
        """
        candidate = base_path + ".new"
        return candidate if os.path.exists(candidate) else base_path

    def build_from_embeddings(
        self,
        embeddings: np.ndarray,
        student_ids: list[str],
        student_names: list[str],
        model_name: str | None = None,
    ) -> None:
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
            index = faiss.IndexFlatIP(dim)  # Inner Product = cosine for L2-normalized
            vecs = embeddings.astype(np.float32)
            faiss.normalize_L2(vecs)
            index.add(vecs)

            faiss.write_index(index, self._index_path)
            students = [
                {"id": sid, "name": sname}
                for sid, sname in zip(student_ids, student_names, strict=False)
            ]
            smap = {
                "schema_version": 1,
                "model": model_name or self._expected_model or "unknown",
                "embedding_dim": int(dim),
                "students": students,
            }
            with open(self._student_map_path, "w", encoding="utf-8") as f:
                json.dump(smap, f, ensure_ascii=False, indent=2)

            self._index = index
            self._student_ids = list(student_ids)
            self._student_names = list(student_names)
            # Keep all metadata vectors aligned with FAISS row order.
            self._student_roll_numbers = ["" for _ in student_ids]
            self._student_branches = ["" for _ in student_ids]
            self._student_sections = ["" for _ in student_ids]
            self._removed_student_ids &= set(self._student_ids)
            logger.info(
                "FAISS index built: %d vectors → %s", index.ntotal, self._index_path
            )

    def remove_student(self, student_id: str) -> bool:
        """
        Right to erasure: mark one student as removed in-memory AND persist to disk.

        X-2 fix: erasure now survives process restarts via _erasure_log.json.
        Note: the student vector remains in the .faiss file until a full index rebuild;
        however, _removed_student_ids is checked on every search and get_student_name()
        call, so they will never be returned in results.
        """
        with self._lock:
            if (
                student_id not in self._student_ids
                and student_id not in self._removed_student_ids
            ):
                logger.warning(
                    "remove_student: student_id='%s' not found in index. Recording erasure anyway.",
                    student_id,
                )
            self._removed_student_ids.add(student_id)
            # X-2: persist immediately so erasure survives restarts
            self._save_erasure_log()
            logger.info(
                "FAISS erase request applied and persisted for student_id=%s",
                student_id,
            )
            return True

    def is_enrolled(self, student_id: str) -> bool:
        """Return True if the student is present in index and not removed."""
        with self._lock:
            return (
                student_id in self._student_ids
                and student_id not in self._removed_student_ids
            )

    def get_student_name(self, student_id: str) -> str:
        """Resolve student name from loaded section/global maps."""
        with self._lock:
            if student_id in self._removed_student_ids:
                return ""

            if self._section_student_ids:
                try:
                    idx = self._section_student_ids.index(student_id)
                    return self._section_student_names[idx]
                except ValueError:
                    pass

            if self._student_ids:
                try:
                    idx = self._student_ids.index(student_id)
                    return self._student_names[idx]
                except ValueError:
                    pass

        return ""

    @property
    def total_enrolled(self) -> int:
        with self._lock:
            return self._index.ntotal if self._index else 0

    @property
    def index(self) -> faiss.Index | None:
        with self._lock:
            return self._index

    @property
    def student_ids(self) -> list[str]:
        with self._lock:
            return list(self._student_ids)
