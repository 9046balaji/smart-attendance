"""
Cross-Camera Re-ID & Spatial Track Fusion Engine.

Merges multi-camera track trajectories across overlapping classroom cameras.
Computes cosine feature similarity between active tracks from Camera 01 and Camera 02,
fusing track histories into a unified global track ID to eliminate duplicate evidence logging.
"""

import math
import logging
from typing import Dict, List, Optional, Any, Tuple

logger = logging.getLogger(__name__)


class CrossCameraTrackFusionEngine:
    """
    Track fusion manager consolidating track IDs across multiple camera streams.
    """

    def __init__(self, similarity_threshold: float = 0.82):
        self.similarity_threshold = similarity_threshold
        self._global_tracks: Dict[str, Dict[str, Any]] = {}
        self._next_global_id = 1000

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Compute cosine similarity between two float vectors."""
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        dot = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1)) or 1.0
        norm2 = math.sqrt(sum(b * b for b in vec2)) or 1.0
        return dot / (norm1 * norm2)

    def register_track(
        self,
        camera_id: str,
        local_track_id: int,
        feature_vector: List[float],
        timestamp: float
    ) -> str:
        """
        Register a track observation from camera_id and assign or merge with a global track ID.
        Returns global_track_id string.
        """
        best_global_id = None
        best_sim = -1.0

        for gid, gdata in self._global_tracks.items():
            if camera_id in gdata["cameras"]:
                # Already observed by same camera in current window
                continue
            
            sim = self._cosine_similarity(feature_vector, gdata["centroid_vector"])
            if sim > best_sim:
                best_sim = sim
                best_global_id = gid

        if best_sim >= self.similarity_threshold and best_global_id:
            # Merge with existing global track
            gdata = self._global_tracks[best_global_id]
            gdata["cameras"].append(camera_id)
            gdata["local_tracks"][camera_id] = local_track_id
            gdata["observations_count"] += 1
            logger.info("Fused track Cam '%s' (ID %d) -> Global Track '%s' (Sim: %.2f)", camera_id, local_track_id, best_global_id, best_sim)
            return best_global_id
        else:
            # Create new global track
            self._next_global_id += 1
            new_gid = f"GLOBAL_TRK_{self._next_global_id}"
            self._global_tracks[new_gid] = {
                "global_id": new_gid,
                "centroid_vector": feature_vector,
                "cameras": [camera_id],
                "local_tracks": {camera_id: local_track_id},
                "created_at": timestamp,
                "observations_count": 1
            }
            logger.info("Registered new Global Track '%s' from Cam '%s' (ID %d)", new_gid, camera_id, local_track_id)
            return new_gid
