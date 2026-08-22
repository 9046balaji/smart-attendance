"""
SmartClass EAP — LRU Sub-Center Pool (P2-1 / Architecture C)

Extends the sub-center K-Means approach (P0-2) with active memory management.
Implements a rolling slot system per student that adapts to appearance changes
while maintaining a locked anchor embedding for identity safety.

ARCHITECTURE (per student):
    Slot 0 (Anchor):  LOCKED — Gold-standard enrollment photo embedding.
                      Never evicted. Guarantees identity preservation.
    Slots 1-4 (Dynamic): Adaptive appearance variants from verified
                         classroom observations. Managed via LRU policy.

UPDATE LOGIC:
    1. New verified edge vector arrives (sim ≥ 0.88 for 5 consecutive days)
    2. Enqueue for evaluation against existing slots
    3. Run K-Means (k=4) across dynamic slots + new vector
    4. If all 4 dynamic slots are full:
       → Evict the slot with fewest successful matches in the last 90 days
       → Insert the new vector into the evicted slot
    5. Log all slot mutations for audit compliance

DATABASE ADDITIONS:
    ALTER TABLE face_embedding
    ADD COLUMN match_count INTEGER DEFAULT 0,
    ADD COLUMN last_matched_at TIMESTAMPTZ,
    ADD COLUMN slot_type VARCHAR(16) DEFAULT 'dynamic',  -- 'anchor' | 'dynamic'
    ADD COLUMN slot_index INTEGER DEFAULT NULL;

USAGE:
    from hub.lru_subcenter_pool import LRUSubCenterPool, PoolConfig

    pool = LRUSubCenterPool(db_manager=db, config=PoolConfig())
    pool.evaluate_candidate("CS2026001", new_embedding_512d)

DEPENDENCIES:
    numpy, scikit-learn (KMeans), hub.database_manager
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class PoolConfig:
    """Configuration for the LRU Sub-Center Pool.

    Attributes:
        max_dynamic_slots: Maximum number of dynamic appearance slots per student.
        anchor_similarity_min: Minimum cosine similarity to anchor for
                               a candidate to be considered valid.
        stability_days: Number of consecutive days a candidate must appear
                        before being accepted into a slot.
        stability_threshold: Cosine similarity threshold for daily stability.
        lru_window_days: Rolling window for match count LRU eviction policy.
        k_reclustering: K for K-Means reclustering after slot insertion.
        min_improvement: Minimum improvement in pool coverage (cosine spread)
                         required to justify a slot replacement.
        audit_dir: Directory for slot mutation audit logs.
    """

    max_dynamic_slots: int = 4
    anchor_similarity_min: float = 0.55
    stability_days: int = 5
    stability_threshold: float = 0.88
    lru_window_days: int = 90
    k_reclustering: int = 4
    min_improvement: float = 0.02
    audit_dir: str = "./faiss_bundle/pool_audit/"


# ──────────────────────────────────────────────────────────────────────────────
# CANDIDATE BUFFER
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class CandidateEntry:
    """Tracks a candidate embedding awaiting stability verification.

    Attributes:
        student_id: Student identifier.
        vector: Candidate 512-dim embedding.
        first_seen: UTC datetime when candidate was first observed.
        daily_sightings: List of dates (YYYY-MM-DD) where similarity
                         exceeded stability_threshold.
    """

    student_id: str
    vector: np.ndarray
    first_seen: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    daily_sightings: list[str] = field(default_factory=list)

    @property
    def consecutive_days(self) -> int:
        """Count consecutive days of sightings from most recent backwards."""
        if not self.daily_sightings:
            return 0

        sorted_days = sorted(self.daily_sightings, reverse=True)
        count = 1
        for i in range(1, len(sorted_days)):
            prev = datetime.strptime(sorted_days[i - 1], "%Y-%m-%d").date()
            curr = datetime.strptime(sorted_days[i], "%Y-%m-%d").date()
            if (prev - curr).days == 1:
                count += 1
            else:
                break
        return count


# ──────────────────────────────────────────────────────────────────────────────
# LRU SUB-CENTER POOL
# ──────────────────────────────────────────────────────────────────────────────


class LRUSubCenterPool:
    """Manages a per-student embedding pool with anchor locking and LRU eviction.

    Each student has:
      - 1 anchor slot (locked, never evicted)
      - Up to max_dynamic_slots dynamic slots for appearance variants

    New appearance candidates are buffered and must demonstrate stability
    (seen on stability_days consecutive days with sim ≥ stability_threshold)
    before being accepted into a dynamic slot.

    When all dynamic slots are full, the least-recently-matched slot is evicted.
    """

    def __init__(
        self,
        db_manager,
        config: PoolConfig | None = None,
    ) -> None:
        """Initialize the LRU pool manager.

        Args:
            db_manager: Hub database manager instance.
            config: Pool configuration. Uses defaults if None.
        """
        self._db = db_manager
        self._config = config or PoolConfig()
        self._candidate_buffer: dict[str, CandidateEntry] = {}
        self._candidate_seq = 0
        self._ensure_audit_dir()

        logger.info(
            "LRUSubCenterPool initialized (max_slots=%d, stability=%d days, lru_window=%d days)",
            self._config.max_dynamic_slots,
            self._config.stability_days,
            self._config.lru_window_days,
        )

    def _ensure_audit_dir(self) -> None:
        """Create audit directory if missing."""
        try:
            os.makedirs(self._config.audit_dir, exist_ok=True)
        except PermissionError:
            self._config.audit_dir = os.path.join("/tmp", os.path.basename(self._config.audit_dir))
            os.makedirs(self._config.audit_dir, exist_ok=True)

    # ─────────────────────────────────────────────────────────────────────────
    # PUBLIC API
    # ─────────────────────────────────────────────────────────────────────────

    def evaluate_candidate(
        self,
        student_id: str,
        candidate_vector: np.ndarray,
        today: str | None = None,
    ) -> dict:
        """Evaluate a new edge observation for potential slot insertion.

        This is the main entry point. Called whenever an edge camera
        produces a high-confidence face embedding for a student.

        Args:
            student_id: Student identifier.
            candidate_vector: L2-normalized 512-dim embedding from edge.
            today: Override date string (YYYY-MM-DD) for testing.

        Returns:
            Status dict with action taken and reasoning.
        """
        today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")

        # L2-normalize candidate
        norm = np.linalg.norm(candidate_vector)
        if norm < 1e-10:
            return {"action": "rejected", "reason": "zero_norm_vector"}
        candidate_vector = candidate_vector / norm

        # Get current pool for this student
        pool = self._get_student_pool(student_id)
        if not pool:
            return {
                "action": "rejected",
                "reason": "no_pool_found",
                "student_id": student_id,
            }

        anchor = pool.get("anchor")
        dynamic_slots = pool.get("dynamic", [])

        # Check similarity to anchor
        if anchor is not None:
            anchor_sim = float(np.dot(candidate_vector, anchor["vector"]))
            if anchor_sim < self._config.anchor_similarity_min:
                return {
                    "action": "rejected",
                    "reason": "below_anchor_similarity",
                    "anchor_sim": anchor_sim,
                    "threshold": self._config.anchor_similarity_min,
                }

        # Check if candidate is already covered by existing slots
        max_existing_sim = 0.0
        for slot in dynamic_slots:
            sim = float(np.dot(candidate_vector, slot["vector"]))
            max_existing_sim = max(max_existing_sim, sim)

        if max_existing_sim > self._config.stability_threshold:
            # Candidate is already well-represented
            return {
                "action": "redundant",
                "reason": "already_covered",
                "max_existing_sim": max_existing_sim,
            }

        # Buffer the candidate for stability tracking.
        #
        # Matching is by cosine similarity, not by an exact hash of the vector
        # bytes. Two observations of the same face on different days are never
        # bit-identical, so a byte-keyed buffer creates a fresh entry every time
        # and consecutive_days can never exceed 1 — which made the entire
        # stability gate unreachable and blocked every promotion.
        buffer_key, entry = self._match_buffered_candidate(student_id, candidate_vector)
        if entry is not None:
            if today not in entry.daily_sightings:
                entry.daily_sightings.append(today)
            # Track the most recent appearance so the promoted vector reflects
            # the current look rather than the first sighting weeks ago.
            entry.vector = candidate_vector.copy()
        else:
            entry = CandidateEntry(
                student_id=student_id,
                vector=candidate_vector.copy(),
                daily_sightings=[today],
            )
            self._candidate_buffer[buffer_key] = entry

        # Check stability requirement
        if entry.consecutive_days < self._config.stability_days:
            return {
                "action": "buffered",
                "reason": "awaiting_stability",
                "consecutive_days": entry.consecutive_days,
                "required_days": self._config.stability_days,
            }

        # Candidate is stable — promote to pool
        result = self._promote_candidate(student_id, entry, dynamic_slots)

        # Clean up buffer
        del self._candidate_buffer[buffer_key]

        return result

    def _match_buffered_candidate(
        self,
        student_id: str,
        candidate_vector: np.ndarray,
    ) -> tuple[str, CandidateEntry | None]:
        """Find the buffered candidate this observation belongs to.

        Returns ``(buffer_key, entry)``. When no buffered candidate for this
        student is within ``stability_threshold`` cosine similarity, ``entry``
        is None and the key is a fresh slot for the caller to populate.
        """
        best_key: str | None = None
        best_sim = -1.0

        for key, buffered in self._candidate_buffer.items():
            if buffered.student_id != student_id:
                continue
            sim = float(np.dot(candidate_vector, buffered.vector))
            if sim > best_sim:
                best_sim = sim
                best_key = key

        if best_key is not None and best_sim >= self._config.stability_threshold:
            return best_key, self._candidate_buffer[best_key]

        # Monotonic slot id — never derived from vector contents.
        self._candidate_seq += 1
        return f"{student_id}#{self._candidate_seq}", None

    def get_pool_status(self, student_id: str) -> dict:
        """Get the current pool status for a student.

        Returns:
            Dict with anchor + dynamic slot information.
        """
        pool = self._get_student_pool(student_id)
        if not pool:
            return {"student_id": student_id, "status": "not_found"}

        anchor = pool.get("anchor")
        dynamic = pool.get("dynamic", [])

        return {
            "student_id": student_id,
            "status": "active",
            "has_anchor": anchor is not None,
            "dynamic_slots_used": len(dynamic),
            "dynamic_slots_max": self._config.max_dynamic_slots,
            "slots": [
                {
                    "index": s.get("slot_index"),
                    "match_count": s.get("match_count", 0),
                    "last_matched": s.get("last_matched_at"),
                }
                for s in dynamic
            ],
        }

    # ─────────────────────────────────────────────────────────────────────────
    # INTERNAL
    # ─────────────────────────────────────────────────────────────────────────

    def _get_student_pool(self, student_id: str) -> dict | None:
        """Fetch the current embedding pool for a student from the database.

        Returns:
            Dict with 'anchor' and 'dynamic' keys, or None.
        """
        try:
            rows = self._db.get_active_embeddings_for_student(student_id)
            if not rows:
                return None

            anchor = None
            dynamic = []
            for row in rows:
                if row.get("slot_type") == "anchor":
                    anchor = row
                else:
                    dynamic.append(row)

            return {"anchor": anchor, "dynamic": dynamic}
        except Exception as e:
            logger.error("Failed to fetch pool for %s: %s", student_id, e)
            return None

    def _promote_candidate(
        self,
        student_id: str,
        entry: CandidateEntry,
        current_dynamic: list[dict],
    ) -> dict:
        """Promote a stable candidate into a dynamic slot.

        If slots are available, inserts directly.
        If full, evicts the least-recently-matched slot — but only if the
        candidate vector increases the angular diversity of the pool, verified
        via a Determinantal Point Process (DPP) volume check.

        WHY DPP instead of K-Means inertia (old implementation):
        sklearn inertia_ = sum-of-squared-Euclidean-distances-to-centroid.
        A genuinely new appearance (beard, weight change) is by definition an
        outlier relative to the existing cluster, so it *increases* inertia.
        The old ``inertia_new > inertia_old → reject`` logic therefore
        blocked every valid novel-appearance update.

        DPP: det(L) for a Gram matrix of unit vectors is maximized when
        vectors are mutually orthogonal (maximum angular volume) and shrinks
        toward 0 as they become collinear.  ``vol_new > vol_old`` correctly
        rewards genuine diversity.
        """
        if len(current_dynamic) < self._config.max_dynamic_slots:
            # Slot available — direct insert
            slot_index = len(current_dynamic) + 1  # 1-based (0 is anchor)
            self._insert_slot(student_id, entry.vector, slot_index)
            self._write_audit(student_id, "insert", slot_index, None)

            return {
                "action": "inserted",
                "slot_index": slot_index,
                "consecutive_days": entry.consecutive_days,
            }

        # All slots full — find LRU victim
        cutoff = datetime.now(timezone.utc) - timedelta(
            days=self._config.lru_window_days,
        )

        # Score each slot by match_count in the LRU window
        slot_scores = []
        for slot in current_dynamic:
            match_count = slot.get("match_count", 0)
            last_matched = slot.get("last_matched_at")

            # Penalize slots that haven't been matched recently
            if last_matched and isinstance(last_matched, str):
                try:
                    last_dt = datetime.fromisoformat(last_matched)
                    if last_dt < cutoff:
                        match_count = 0  # Stale — treat as zero
                except ValueError:
                    pass

            slot_scores.append((slot.get("slot_index", 0), match_count, slot))

        # Evict slot with lowest match count (LRU)
        slot_scores.sort(key=lambda x: x[1])
        victim_index, victim_count, _victim_slot = slot_scores[0]

        # ── DPP Volumetric Coverage Check ─────────────────────────────────────
        # Build existing vector matrix (M x 512, already L2-normalized)
        existing_vectors = np.array(
            [s["vector"] for s in current_dynamic],
            dtype=np.float32,
        )
        M = existing_vectors.shape[0]

        # Gram matrix for current slot set
        L_old = np.dot(existing_vectors, existing_vectors.T)
        # Small diagonal regularization prevents numerical singularity when
        # vectors are near-collinear (pool max_dynamic_slots is small, so
        # det is numerically tractable with 1e-4 regularization)
        vol_old = float(np.linalg.det(L_old + np.eye(M) * 1e-4))

        # Propose replacement: swap in candidate at victim's slot position
        victim_array_idx = victim_index - 1  # 1-based slot → 0-based array index
        new_vectors = existing_vectors.copy()
        if 0 <= victim_array_idx < M:
            candidate_norm = np.linalg.norm(entry.vector)
            new_vectors[victim_array_idx] = (
                entry.vector / candidate_norm if candidate_norm > 1e-10 else entry.vector
            )
        else:
            logger.warning(
                "DPP check: victim_array_idx %d out of range for %d slots; "
                "skipping DPP gate and allowing insert",
                victim_array_idx,
                M,
            )
            # Out-of-range index: allow insert without DPP gate
            self._evict_slot(student_id, victim_index)
            self._insert_slot(student_id, entry.vector, victim_index)
            self._write_audit(student_id, "evict_insert", victim_index, victim_count)
            return {
                "action": "replaced",
                "evicted_slot": victim_index,
                "evicted_match_count": victim_count,
                "consecutive_days": entry.consecutive_days,
            }

        L_new = np.dot(new_vectors, new_vectors.T)
        vol_new = float(np.linalg.det(L_new + np.eye(M) * 1e-4))

        logger.debug(
            "DPP volume check for student %s: vol_old=%.6f vol_new=%.6f required_gain=%.2f%%",
            student_id,
            vol_old,
            vol_new,
            self._config.min_improvement * 100,
        )

        # Reject if the proposed swap does not improve angular diversity
        if vol_new <= vol_old * (1.0 + self._config.min_improvement):
            return {
                "action": "rejected",
                "reason": "no_volumetric_coverage_improvement",
                "vol_old": vol_old,
                "vol_new": vol_new,
                "min_improvement": self._config.min_improvement,
            }

        # Perform eviction + insertion
        self._evict_slot(student_id, victim_index)
        self._insert_slot(student_id, entry.vector, victim_index)
        self._write_audit(
            student_id,
            "evict_insert",
            victim_index,
            victim_count,
        )

        return {
            "action": "replaced",
            "evicted_slot": victim_index,
            "evicted_match_count": victim_count,
            "consecutive_days": entry.consecutive_days,
        }

    def _insert_slot(
        self,
        student_id: str,
        vector: np.ndarray,
        slot_index: int,
    ) -> None:
        """Insert a new embedding into a dynamic slot in the database."""
        try:
            self._db.insert_pool_embedding(
                student_id=student_id,
                vector=vector,
                slot_type="dynamic",
                slot_index=slot_index,
            )
            logger.info(
                "Inserted dynamic slot %d for student %s",
                slot_index,
                student_id,
            )
        except Exception as e:
            logger.error(
                "Failed to insert slot %d for %s: %s",
                slot_index,
                student_id,
                e,
            )

    def _evict_slot(self, student_id: str, slot_index: int) -> None:
        """Deactivate a dynamic slot in the database."""
        try:
            self._db.deactivate_pool_slot(student_id, slot_index)
            logger.info(
                "Evicted dynamic slot %d for student %s",
                slot_index,
                student_id,
            )
        except Exception as e:
            logger.error(
                "Failed to evict slot %d for %s: %s",
                slot_index,
                student_id,
                e,
            )

    def _write_audit(
        self,
        student_id: str,
        action: str,
        slot_index: int | None,
        evicted_count: int | None,
    ) -> None:
        """Write a JSONL audit entry for pool mutations."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "student_id": student_id,
            "action": action,
            "slot_index": slot_index,
            "evicted_match_count": evicted_count,
        }

        filepath = os.path.join(
            self._config.audit_dir,
            f"pool_mutations_{datetime.now(timezone.utc).strftime('%Y%m')}.jsonl",
        )
        try:
            with open(filepath, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError as e:
            logger.error("Failed to write pool audit: %s", e)
