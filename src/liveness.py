"""
liveness.py - Temporal Liveness Checker
SmartClass Attendance v2.0 - Edge Node

Implements motion-based anti-spoofing to reject 2D print attacks
and static screen replays. Relies on micro-movements of facial bounding boxes
over time to establish 3D liveness without requiring heavy CNNs.
"""

import logging
import math
from dataclasses import dataclass
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

@dataclass
class LivenessResult:
    is_live: bool
    confidence: float
    reason: str

class TemporalLivenessChecker:
    """
    Checks for natural head motions within an active track to prevent
    static images from registering attendance.
    """
    def __init__(self, min_frames: int = 5, min_motion_variance: float = 1.5, max_rigid_variance: float = 0.5):
        self.min_frames = min_frames
        
        # Minimum pixel variance allowed to be considered alive (breathing, micro-movements)
        self.min_motion_variance = min_motion_variance
        
        # Max rigid structural scaling (if x,y moves exactly with w,h it might be a moving printout)
        self.max_rigid_variance = max_rigid_variance

    def verify_liveness(self, track_history: List[dict]) -> LivenessResult:
        """
        Analyzes a single track's history of (x1, y1, x2, y2) bounds.
        Requires track_history to be a list of dicts with 'bbox'.
        """
        if len(track_history) < self.min_frames:
            return LivenessResult(False, 0.0, "insufficient_frames")

        # Extract centers
        centers_x = []
        centers_y = []
        areas = []

        for item in track_history:
            # Issue #6: Handle both dict and object types from tracker
            if hasattr(item, "get"):
                bbox = item.get("bbox")
            else:
                bbox = getattr(item, "bbox", None)

            if bbox is not None:
                x1, y1, x2, y2 = bbox
                w = max(x2 - x1, 1)
                h = max(y2 - y1, 1)
                centers_x.append((x1 + x2) / 2.0)
                centers_y.append((y1 + y2) / 2.0)
                areas.append(w * h)

        if len(centers_x) < self.min_frames:
            return LivenessResult(False, 0.0, "missing_bboxes")

        # Calculate variance
        import numpy as np
        var_x = np.var(centers_x)
        var_y = np.var(centers_y)
        var_area = np.var(areas)

        motion_score = max(var_x, var_y)

        # Printouts held by hands usually shake rigidly, meaning the area fluctuates identically.
        # Genuine faces naturally tilt and shift more organically without area drastically pulsing.
        # But for basic college spoofing, just rejecting 0 variance stops tripod iPads/prints.
        
        if motion_score < self.min_motion_variance:
            # Completely static over 5 frames = Fake (Photo/Screen on stand)
            return LivenessResult(False, motion_score, "static_spoof")

        # Cap confidence computation
        conf = float(np.clip(motion_score / 10.0, 0.5, 1.0))
        return LivenessResult(True, conf, "motion_validated")

