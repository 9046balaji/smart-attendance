import time
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)

class IdentityEvidenceEngine:
    """
    Surveillance-grade global identity fusion engine.
    Aggregates FAISS similarities across multiple tracks and frames globally,
    preventing frame-first decision failures on blurry or distant faces.
    """
    def __init__(self, max_evidence_age=5.0, cleanup_interval=10.0):
        self.max_evidence_age = max_evidence_age
        self.cleanup_interval = cleanup_interval
        # Mapping: student_id -> list of evidence dicts
        self.pool = defaultdict(list)
        self.last_cleanup = time.time()

    def get_quality_weight(self, box_width, box_height):
        """
        Face size-based confidence weighting.
        """
        max_dim = max(box_width, box_height)
        if max_dim >= 100:
            return 1.0
        elif max_dim >= 60:
            return 0.8
        else:
            return 0.5

    def add_evidence(self, candidates, track_id, bbox):
        """
        Adds Top-K FAISS results to the global identity pool.
        
        Args:
            candidates: List of SearchCandidate objects.
            track_id: Integer tracker ID.
            bbox: (x1, y1, x2, y2) of the face.
        """
        self._cleanup()
        if not candidates:
            return

        box_w = bbox[2] - bbox[0]
        box_h = bbox[3] - bbox[1]
        weight = self.get_quality_weight(box_w, box_h)
        now = time.time()

        for cand in candidates:
            # We don't ingest extremely low scores to avoid memory pollution
            if cand.similarity < 0.15:
                continue
                
            weighted_sim = cand.similarity * weight
            self.pool[cand.id].append({
                "ts": now,
                "track_id": track_id,
                "sim": weighted_sim,
                "raw_sim": cand.similarity,
                "quality": weight
            })

    def evaluate(self):
        """
        Evaluates the global identity pool and yields verified students.
        Returns:
            verified: List of (student_id, avg_weighted_score, frame_count)
        """
        accepted = []
        now = time.time()
        
        for student_id, evidence_list in list(self.pool.items()):
            # Temporal expiry
            valid_evidence = [e for e in evidence_list if now - e["ts"] <= self.max_evidence_age]
            self.pool[student_id] = valid_evidence
            
            if not valid_evidence:
                continue
                
            # Aggregate metrics
            scores = [e["sim"] for e in valid_evidence]
            count = len(scores)
            avg_score = sum(scores) / count
            
            # Adaptive Threshold Matrix
            if count == 1:
                threshold = 0.60
            elif count <= 3:
                threshold = 0.50
            else:
                threshold = 0.40
                
            if avg_score >= threshold:
                accepted.append((student_id, avg_score, count))

        return accepted

    def clear_identity(self, student_id):
        """
        Purges identity evidence after a successful attendance mark
        to prevent duplicate triggers.
        """
        if student_id in self.pool:
            del self.pool[student_id]

    def _cleanup(self):
        now = time.time()
        if now - self.last_cleanup < self.cleanup_interval:
            return
        self.last_cleanup = now
        
        for student_id in list(self.pool.keys()):
            valid_evidence = [e for e in self.pool[student_id] if now - e["ts"] <= self.max_evidence_age]
            if not valid_evidence:
                del self.pool[student_id]
            else:
                self.pool[student_id] = valid_evidence
