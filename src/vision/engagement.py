"""
RTMPose Edge Engagement Engine.

Parses 17 COCO body keypoints per student, estimates head pose angles (pitch, yaw, roll),
and classifies attentiveness state (ATTENTIVE vs DISTRACTED).
"""

import logging

import numpy as np

logger = logging.getLogger(__name__)


class ClassroomEngagementAnalyzer:
    """
    Analyzes classroom engagement using RTMPose keypoint layouts.
    Keypoints Map (COCO 17):
    0: Nose, 1: L_Eye, 2: R_Eye, 3: L_Ear, 4: R_Ear, 5: L_Shoulder, 6: R_Shoulder
    """

    def __init__(self, model_path: str | None = None):
        self.model_path = model_path
        # We wrap ONNX Runtime session if model_path is provided
        self.session = None
        if model_path:
            try:
                import onnxruntime as ort
                self.session = ort.InferenceSession(model_path)
                logger.info("RTMPose session initialized from %s", model_path)
            except Exception as e:
                logger.warning("Failed to initialize RTMPose ONNX session: %s. Using fallback mode.", e)

    def compute_attentiveness(self, pose_landmarks: np.ndarray) -> dict:
        """
        Estimates yaw and pitch from COCO 17 landmarks and classifies engagement.

        Args:
            pose_landmarks: np.ndarray of shape (17, 2) or (17, 3) representing keypoint coordinates.

        Returns:
            Dict containing:
                "verdict": "ATTENTIVE" or "DISTRACTED"
                "yaw": float
                "pitch": float
                "confidence": float
        """
        if pose_landmarks is None or len(pose_landmarks) < 7:
            return {
                "verdict": "DISTRACTED",
                "yaw": 0.0,
                "pitch": 0.0,
                "confidence": 0.0
            }

        # Extracted coordinates
        nose = pose_landmarks[0]
        l_eye = pose_landmarks[1]
        r_eye = pose_landmarks[2]
        l_ear = pose_landmarks[3]
        r_ear = pose_landmarks[4]
        l_shoulder = pose_landmarks[5]
        r_shoulder = pose_landmarks[6]

        # 1. Yaw Estimation
        # Yaw is horizontal displacement ratio between nose and ears
        ear_width = r_ear[0] - l_ear[0]
        if abs(ear_width) > 1e-5:
            yaw = ((nose[0] - l_ear[0]) / ear_width - 0.5) * 180.0
        else:
            yaw = 0.0

        # 2. Pitch Estimation
        # Pitch is vertical displacement ratio between eyes and nose relative to shoulders
        eye_center_y = (l_eye[1] + r_eye[1]) / 2.0
        shoulder_center_y = (l_shoulder[1] + r_shoulder[1]) / 2.0
        
        nose_eye_diff = nose[1] - eye_center_y
        shoulder_nose_diff = shoulder_center_y - nose[1]

        if abs(shoulder_nose_diff) > 1e-5:
            pitch = (nose_eye_diff / shoulder_nose_diff) * 90.0
        else:
            pitch = 0.0

        # Bound calculations
        yaw = float(np.clip(yaw, -90.0, 90.0))
        pitch = float(np.clip(pitch, -90.0, 90.0))

        # Attentiveness classification rule:
        # ATTENTIVE if |yaw| <= 20.0 and pitch <= 15.0
        is_attentive = (abs(yaw) <= 20.0) and (pitch <= 15.0)
        verdict = "ATTENTIVE" if is_attentive else "DISTRACTED"

        # Mock confidence based on pose distance
        confidence = float(np.clip(1.0 - (abs(yaw) / 180.0) - (abs(pitch) / 180.0), 0.0, 1.0))

        return {
            "verdict": verdict,
            "yaw": yaw,
            "pitch": pitch,
            "confidence": confidence
        }
