"""Quality gate checks for enrollment images.

P0-4: Replaced legacy Haar cascade detectors (2003 technology) with
MediaPipe FaceMesh 468-point landmarks for robust eye/pose detection.

Quality gates implemented:
  1. Resolution — minimum pixel count for face embedding extraction
  2. Lighting — brightness, contrast, exposure, shadow detection
  3. Blur — Laplacian variance for sharpness
  4. Occlusion — Eye Aspect Ratio (EAR) via MediaPipe FaceMesh + face region variance
  5. Pose — Yaw/pitch/roll estimation from MediaPipe 3D landmarks
"""

import logging

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# MediaPipe lazy import (graceful fallback to Haar if unavailable)
# ---------------------------------------------------------------------------
_MEDIAPIPE_AVAILABLE = False
try:
    import mediapipe as mp

    _MEDIAPIPE_AVAILABLE = True
except ImportError:
    logger.warning(
        "mediapipe not installed — quality gates will use legacy Haar cascades. "
        "Install with: pip install mediapipe==0.10.14"
    )

# MediaPipe FaceMesh landmark indices for Eye Aspect Ratio (EAR)
# Reference:
# https://github.com/google/mediapipe/blob/master/mediapipe/modules/face_geometry/data/canonical_face_model_uv_visualization.png
# Each eye has 6 key points arranged as:
#   p1 (outer corner) -- p2 (upper outer) -- p3 (upper inner) -- p4 (inner corner)
#                     -- p6 (lower outer) -- p5 (lower inner) --
#
# EAR = (||p2 - p6|| + ||p3 - p5||) / (2 * ||p1 - p4||)
_LEFT_EYE_LANDMARKS = [33, 160, 158, 133, 153, 144]  # p1, p2, p3, p4, p5, p6
_RIGHT_EYE_LANDMARKS = [362, 385, 387, 263, 373, 380]  # p1, p2, p3, p4, p5, p6

# Mouth landmarks for lower-face occlusion detection
_UPPER_LIP = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291]
_LOWER_LIP = [146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 61]

# Key facial landmarks for pose estimation (solvePnP)
_POSE_LANDMARKS = {
    "nose_tip": 1,
    "chin": 152,
    "left_eye_outer": 33,
    "right_eye_outer": 263,
    "left_mouth": 61,
    "right_mouth": 291,
}


# ===========================================================================
# Gate 1: Resolution
# ===========================================================================
#: Recognizer input size. A face region at or above this needs no upscaling,
#: which is what actually determines embedding quality.
_EMBEDDING_INPUT_SIDE = 112

#: Fraction of the frame a face occupies when no measurement is supplied.
#: Only used as a fallback — pass ``face_ratio`` whenever the detector has run.
_ASSUMED_FACE_FRAME_FRACTION = 0.15


def check_resolution(img: np.ndarray, face_ratio: float | None = None) -> dict:
    """Check whether the image carries enough face pixels to embed reliably.

    What matters is the resolution of the *face region*, not the megapixel
    count of the whole frame: a tightly cropped 476x476 ID photo where the face
    fills the frame provides far more usable detail than a 12MP group shot
    where the face is 60px across.

    Args:
        img: Source image (BGR).
        face_ratio: Measured fraction of the frame occupied by the detected
            face, when available. Without it the function falls back to a
            coarse assumption, which is wrong for cropped portraits and will
            under-estimate face resolution.

    Returns:
        ``{"status": "PASS"|"FLAG"|"REJECT", "issues": [...]}``
    """
    h, w = img.shape[:2]
    total_pixels = w * h
    megapixels = total_pixels / 1_000_000

    ratio = face_ratio if face_ratio and face_ratio > 0 else _ASSUMED_FACE_FRAME_FRACTION
    face_side = int((total_pixels * ratio) ** 0.5)
    measured = face_ratio is not None and face_ratio > 0

    issues: list[str] = []
    status = "PASS"

    if w < _EMBEDDING_INPUT_SIDE or h < _EMBEDDING_INPUT_SIDE:
        issues.append(
            f"Image is smaller than the {_EMBEDDING_INPUT_SIDE}x{_EMBEDDING_INPUT_SIDE} "
            f"recognizer input ({w}x{h})."
        )
        status = "REJECT"

    # The decisive test: does the face region meet the recognizer's input size?
    if face_side < _EMBEDDING_INPUT_SIDE:
        qualifier = "" if measured else "Estimated "
        issues.append(
            f"{qualifier}face resolution (~{face_side}x{face_side}px) is below the "
            f"{_EMBEDDING_INPUT_SIDE}x{_EMBEDDING_INPUT_SIDE} minimum required for "
            f"face embeddings; the crop will be upscaled."
        )
        status = "REJECT"
    elif face_side < _EMBEDDING_INPUT_SIDE * 1.5 and status == "PASS":
        issues.append(
            f"Face resolution (~{face_side}x{face_side}px) leaves little margin above "
            f"the {_EMBEDDING_INPUT_SIDE}px recognizer input."
        )
        status = "FLAG"

    # Whole-frame size is only meaningful when the face region was not
    # measured. Once a detected face comfortably exceeds the recognizer input,
    # frame megapixels say nothing further about embedding quality — flagging
    # on it would mark every tightly-cropped portrait without discriminating
    # between good and bad ones.
    if not measured and total_pixels < 300_000 and status == "PASS":
        issues.append(
            f"Low overall resolution ({megapixels:.2f}MP) and face size was not "
            f"measured; capture at higher resolution or run detection first."
        )
        status = "FLAG"

    return {"status": status, "issues": issues}


# ===========================================================================
# Gate 2: Lighting
# ===========================================================================
def check_lighting(img: np.ndarray) -> dict:
    """Checks the lighting conditions of the student photo - brightness, contrast, exposure."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    avg_brightness = float(gray.mean())
    std_brightness = float(gray.std())

    hist, _ = np.histogram(gray.ravel(), bins=256, range=(0, 256))
    dark_pixels = hist[:50].sum() / gray.size
    bright_pixels = hist[200:].sum() / gray.size

    issues = []
    if avg_brightness < 50:
        issues.append("TOO_DARK: Average brightness is very low.")
    elif avg_brightness < 80:
        issues.append("SLIGHTLY_DARK: Image could use more light.")

    if avg_brightness > 220:
        issues.append("OVEREXPOSED: Image is too bright/washed out.")
    elif avg_brightness > 200:
        issues.append("SLIGHTLY_BRIGHT: Image is a bit bright.")

    if std_brightness < 25:
        issues.append("LOW_CONTRAST: Image has very low contrast.")

    if dark_pixels > 0.4:
        issues.append("SHADOWS: Large dark areas detected.")

    if bright_pixels > 0.4:
        issues.append("HIGHLIGHTS: Large overexposed areas.")

    if not issues:
        status = "PASS"
    elif any("TOO_DARK" in i or "OVEREXPOSED" in i for i in issues):
        status = "REJECT"
    else:
        status = "FLAG"

    return {"status": status, "issues": issues}


# ===========================================================================
# Gate 3: Blur
# ===========================================================================
def check_blur(img: np.ndarray) -> dict:
    """Checks if an image is blurry using Laplacian variance."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # We use scipy-like filter for exact match with the tool or just OpenCV's Laplacian
    # The tool uses: laplacian = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]])
    variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    issues = []
    if variance < 50:
        status = "REJECT"
        issues.append("Image is very blurry.")
    elif variance < 100:
        status = "FLAG"
        issues.append("Image is somewhat blurry.")
    else:
        status = "PASS"

    return {"status": status, "issues": issues}


# ===========================================================================
# Gate 4: Occlusion (P0-4: MediaPipe EAR — replaces Haar cascades)
# ===========================================================================
def _compute_ear(landmarks: list, eye_indices: list) -> float:
    """Compute Eye Aspect Ratio (EAR) from 6 landmark points.

    EAR = (||p2 - p6|| + ||p3 - p5||) / (2 * ||p1 - p4||)

    A fully open eye yields EAR ≈ 0.25-0.35.
    A closed eye (blink) yields EAR < 0.20.

    Args:
        landmarks: List of (x, y) coordinates from MediaPipe FaceMesh.
        eye_indices: 6 landmark indices [p1, p2, p3, p4, p5, p6].

    Returns:
        Eye aspect ratio (float).
    """
    p1 = np.array(landmarks[eye_indices[0]])
    p2 = np.array(landmarks[eye_indices[1]])
    p3 = np.array(landmarks[eye_indices[2]])
    p4 = np.array(landmarks[eye_indices[3]])
    p5 = np.array(landmarks[eye_indices[4]])
    p6 = np.array(landmarks[eye_indices[5]])

    # Vertical distances
    v1 = np.linalg.norm(p2 - p6)
    v2 = np.linalg.norm(p3 - p5)

    # Horizontal distance
    h = np.linalg.norm(p1 - p4)

    if h < 1e-6:
        return 0.0

    return (v1 + v2) / (2.0 * h)


def _check_mouth_visibility(landmarks: list, h: int, w: int) -> str | None:
    """Check if mouth region is visible (not occluded by mask/hand).

    Uses the vertical spread of lip landmarks relative to face height.
    A visible mouth has measurable vertical spread between upper and lower lips.
    """
    try:
        upper_y = np.mean([landmarks[i][1] for i in _UPPER_LIP])
        lower_y = np.mean([landmarks[i][1] for i in _LOWER_LIP])
        lip_spread = abs(lower_y - upper_y) / h

        if lip_spread < 0.005:
            return "Lower face region unclear - possible mask or hand covering mouth area."
    except (IndexError, KeyError):
        pass
    return None


def check_occlusion(img: np.ndarray) -> dict:
    """Checks for face occlusions using MediaPipe FaceMesh EAR.

    P0-4: Replaces legacy Haar cascade detector with MediaPipe 468-point
    Face Mesh landmarks. The Eye Aspect Ratio (EAR) formula provides
    robust eye-openness detection that works reliably with glasses,
    non-frontal poses, and varying lighting conditions.

    Falls back to Haar cascade if MediaPipe is not available.
    """
    if _MEDIAPIPE_AVAILABLE:
        return _check_occlusion_mediapipe(img)
    else:
        return _check_occlusion_haar_fallback(img)


def _check_occlusion_mediapipe(img: np.ndarray) -> dict:
    """MediaPipe FaceMesh-based occlusion detection (primary — P0-4)."""
    h, w = img.shape[:2]
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    # Initialize FaceMesh (static image mode for enrollment photos)
    face_mesh = mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.5,
    )

    results = face_mesh.process(rgb)
    face_mesh.close()

    if not results.multi_face_landmarks:
        # No face mesh detected — skip (let InsightFace handle detection later)
        return {"status": "PASS", "issues": []}

    face_lm = results.multi_face_landmarks[0]

    # Convert normalized landmarks to pixel coordinates
    landmarks = [(lm.x * w, lm.y * h) for lm in face_lm.landmark]

    issues = []

    # --- Eye Aspect Ratio (EAR) for both eyes ---
    left_ear = _compute_ear(landmarks, _LEFT_EYE_LANDMARKS)
    right_ear = _compute_ear(landmarks, _RIGHT_EYE_LANDMARKS)
    avg_ear = (left_ear + right_ear) / 2.0

    if avg_ear < 0.20:
        issues.append(
            f"Eyes appear closed (EAR={avg_ear:.2f} < 0.20). "
            f"Left EAR={left_ear:.2f}, Right EAR={right_ear:.2f}."
        )
    elif avg_ear < 0.25:
        issues.append(
            f"Eye aspect ratio low — possible blink or squint "
            f"(EAR={avg_ear:.2f}). Left={left_ear:.2f}, Right={right_ear:.2f}."
        )

    # Check individual eye asymmetry (one eye closed / winking)
    if left_ear > 0.01 and right_ear > 0.01:
        ear_ratio = min(left_ear, right_ear) / max(left_ear, right_ear)
        if ear_ratio < 0.5:
            issues.append(
                f"Significant eye asymmetry detected (ratio={ear_ratio:.2f}). "
                "One eye may be occluded or winking."
            )

    # --- Lower face (mouth) occlusion ---
    mouth_issue = _check_mouth_visibility(landmarks, h, w)
    if mouth_issue:
        issues.append(mouth_issue)

    # --- Face region texture variance (uniform occlusion, e.g. hand over face) ---
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Extract face bounding box from landmarks
    lm_x = [lm[0] for lm in landmarks]
    lm_y = [lm[1] for lm in landmarks]
    x1 = max(0, int(min(lm_x)))
    y1 = max(0, int(min(lm_y)))
    x2 = min(w, int(max(lm_x)))
    y2 = min(h, int(max(lm_y)))
    if x2 > x1 and y2 > y1:
        face_roi = gray[y1:y2, x1:x2]
        face_std = float(face_roi.std())
        if face_std < 20:
            issues.append("Very low variation in face region - possible uniform occlusion.")

    # --- Determine status ---
    if not issues:
        return {"status": "PASS", "issues": []}
    elif avg_ear < 0.20:
        return {"status": "REJECT", "issues": issues}
    else:
        return {"status": "FLAG", "issues": issues}


def _check_occlusion_haar_fallback(img: np.ndarray) -> dict:
    """Legacy Haar cascade fallback (used only when MediaPipe is unavailable).

    Note: This is the deprecated path. MediaPipe EAR is strongly preferred
    due to Haar's high false-negative rate with glasses and non-frontal poses.
    """
    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.05, 6, minSize=(80, 80))

    if len(faces) == 0:
        return {"status": "PASS", "issues": []}

    x, y, fw, fh = faces[0]
    face_roi = gray[y : y + fh, x : x + fw]

    upper_face = face_roi[: fh // 2, :]
    eyes = eye_cascade.detectMultiScale(upper_face, 1.1, 5, minSize=(15, 15))

    face_std = float(face_roi.std())

    issues = []
    if len(eyes) < 2:
        issues.append("Eyes may be occluded (sunglasses, hair, or looking away).")
    if face_std < 20:
        issues.append("Very low variation in face region - possible uniform occlusion.")

    if not issues:
        return {"status": "PASS", "issues": []}
    elif len(eyes) < 2:
        return {"status": "REJECT", "issues": issues}
    else:
        return {"status": "FLAG", "issues": issues}


# ===========================================================================
# Gate 5: Pose (P0-4: MediaPipe 3D landmarks — replaces Haar cascades)
# ===========================================================================
def check_pose(img: np.ndarray) -> dict:
    """Estimates head pose from facial landmarks to check if face is frontal.

    P0-4: Uses MediaPipe FaceMesh 468-point 3D landmarks for accurate
    yaw/pitch/roll estimation via solvePnP. Falls back to Haar cascade
    if MediaPipe is unavailable.
    """
    if _MEDIAPIPE_AVAILABLE:
        return _check_pose_mediapipe(img)
    else:
        return _check_pose_haar_fallback(img)


def _check_pose_mediapipe(img: np.ndarray) -> dict:
    """MediaPipe FaceMesh-based pose estimation (primary — P0-4).

    Uses 6 key landmarks (nose tip, chin, eye corners, mouth corners)
    with solvePnP to estimate yaw, pitch, and roll angles.
    """
    h, w = img.shape[:2]
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    face_mesh = mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.5,
    )

    results = face_mesh.process(rgb)
    face_mesh.close()

    if not results.multi_face_landmarks:
        return {"status": "PASS", "issues": []}

    face_lm = results.multi_face_landmarks[0]

    # Extract 2D image points for solvePnP
    image_points = np.array(
        [
            (
                face_lm.landmark[_POSE_LANDMARKS["nose_tip"]].x * w,
                face_lm.landmark[_POSE_LANDMARKS["nose_tip"]].y * h,
            ),
            (
                face_lm.landmark[_POSE_LANDMARKS["chin"]].x * w,
                face_lm.landmark[_POSE_LANDMARKS["chin"]].y * h,
            ),
            (
                face_lm.landmark[_POSE_LANDMARKS["left_eye_outer"]].x * w,
                face_lm.landmark[_POSE_LANDMARKS["left_eye_outer"]].y * h,
            ),
            (
                face_lm.landmark[_POSE_LANDMARKS["right_eye_outer"]].x * w,
                face_lm.landmark[_POSE_LANDMARKS["right_eye_outer"]].y * h,
            ),
            (
                face_lm.landmark[_POSE_LANDMARKS["left_mouth"]].x * w,
                face_lm.landmark[_POSE_LANDMARKS["left_mouth"]].y * h,
            ),
            (
                face_lm.landmark[_POSE_LANDMARKS["right_mouth"]].x * w,
                face_lm.landmark[_POSE_LANDMARKS["right_mouth"]].y * h,
            ),
        ],
        dtype=np.float64,
    )

    # 3D model points (generic face model, origin at nose tip)
    model_points = np.array(
        [
            (0.0, 0.0, 0.0),  # Nose tip
            (0.0, -330.0, -65.0),  # Chin
            (-225.0, 170.0, -135.0),  # Left eye outer corner
            (225.0, 170.0, -135.0),  # Right eye outer corner
            (-150.0, -150.0, -125.0),  # Left mouth corner
            (150.0, -150.0, -125.0),  # Right mouth corner
        ],
        dtype=np.float64,
    )

    # Camera internals (approximate from image dimensions)
    focal_length = w
    center = (w / 2, h / 2)
    camera_matrix = np.array(
        [
            [focal_length, 0, center[0]],
            [0, focal_length, center[1]],
            [0, 0, 1],
        ],
        dtype=np.float64,
    )
    dist_coeffs = np.zeros((4, 1))

    success, rotation_vec, _ = cv2.solvePnP(
        model_points,
        image_points,
        camera_matrix,
        dist_coeffs,
        flags=cv2.SOLVEPNP_ITERATIVE,
    )

    if not success:
        return {
            "status": "FLAG",
            "issues": ["Could not estimate head pose from landmarks."],
        }

    # Convert rotation vector to Euler angles
    rotation_mat, _ = cv2.Rodrigues(rotation_vec)
    cv2.hconcat([rotation_mat, np.zeros((3, 1))])
    _, _, _, _, _, _, euler_angles = cv2.decomposeProjectionMatrix(
        cv2.hconcat([rotation_mat, np.zeros((3, 1), dtype=np.float64)])
    )

    pitch = float(euler_angles[0])
    yaw = float(euler_angles[1])
    roll = float(euler_angles[2])

    issues = []
    if abs(yaw) > 25:
        issues.append(f"Head appears turned to one side (yaw: {yaw:.1f}°).")
    elif abs(yaw) > 15:
        issues.append(f"Slight head turn detected (yaw: {yaw:.1f}°).")

    if abs(pitch) > 20:
        issues.append(f"Head is tilted up/down (pitch: {pitch:.1f}°).")

    if abs(roll) > 15:
        issues.append(f"Head is tilted sideways (roll: {roll:.1f}°).")
    elif abs(roll) > 10:
        issues.append(f"Slight head tilt detected (roll: {roll:.1f}°).")

    if not issues:
        return {"status": "PASS", "issues": []}
    else:
        severity = "REJECT" if abs(yaw) > 35 or abs(pitch) > 30 or abs(roll) > 25 else "FLAG"
        return {"status": severity, "issues": issues}


def _check_pose_haar_fallback(img: np.ndarray) -> dict:
    """Legacy Haar cascade fallback for pose estimation.

    Note: This is the deprecated path. MediaPipe solvePnP is strongly
    preferred for accurate 3D head pose estimation.
    """
    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    eye_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.05, 6, minSize=(80, 80))
    if len(faces) == 0:
        return {"status": "PASS", "issues": []}

    x, y, fw, fh = faces[0]
    face_roi = gray[y : y + fh, x : x + fw]

    eyes = eye_cascade.detectMultiScale(face_roi, 1.1, 5, minSize=(20, 20))

    if len(eyes) < 2:
        return {
            "status": "FLAG",
            "issues": ["Could not detect both eyes clearly for pose estimation."],
        }

    eyes_sorted = sorted(eyes[:2], key=lambda e: e[0])
    le_x, le_y, le_w, le_h = eyes_sorted[0]
    re_x, re_y, re_w, re_h = eyes_sorted[1]

    le_cx = (le_x + le_w / 2) / fw
    re_cx = (re_x + re_w / 2) / fw
    le_cy = (le_y + le_h / 2) / fh
    re_cy = (re_y + re_h / 2) / fh

    eye_mid_x = (le_cx + re_cx) / 2
    yaw_deviation = abs(eye_mid_x - 0.5)

    roll_angle = np.degrees(np.arctan2(re_cy - le_cy, re_cx - le_cx))

    left_space = le_cx
    right_space = 1.0 - re_cx
    symmetry_ratio = min(left_space, right_space) / (max(left_space, right_space) + 1e-5)

    issues = []
    if yaw_deviation > 0.12:
        issues.append(f"Head appears turned to one side (yaw deviation: {yaw_deviation:.2f}).")
    if abs(roll_angle) > 15:
        issues.append(f"Head is tilted (roll: {roll_angle:.1f} degrees).")
    if symmetry_ratio < 0.4:
        issues.append("Face appears asymmetric in frame - may indicate significant head turn.")

    if not issues:
        return {"status": "PASS", "issues": []}
    else:
        severity = "REJECT" if yaw_deviation > 0.2 or abs(roll_angle) > 25 else "FLAG"
        return {"status": severity, "issues": issues}


# ===========================================================================
# Aggregate runner
# ===========================================================================
def run_all_quality_checks(img: np.ndarray) -> dict:
    """Runs all checks and aggregates the results."""
    checks = {
        "resolution": check_resolution(img),
        "lighting": check_lighting(img),
        "blur": check_blur(img),
        "occlusion": check_occlusion(img),
        "pose": check_pose(img),
    }

    # Aggregate
    overall_status = "PASS"
    all_issues = []
    for name, result in checks.items():
        if result["status"] == "REJECT":
            overall_status = "REJECT"
            all_issues.extend([f"[{name}] {i}" for i in result["issues"]])
        elif result["status"] == "FLAG" and overall_status != "REJECT":
            overall_status = "FLAG"
            all_issues.extend([f"[{name}] {i}" for i in result["issues"]])
        elif result["status"] == "FLAG":
            all_issues.extend([f"[{name}] {i}" for i in result["issues"]])

    return {
        "status": overall_status,
        "issues": all_issues,
        "details": checks,
    }
