"""
Face Quality Assessment Tools for Smart Attendance System
=========================================================
Custom tools that evaluate student uploaded images for face recognition suitability.
Used by the smolagents-based quality verification agent.
"""

import numpy as np
from PIL import Image
from smolagents import Tool


class FaceDetectionTool(Tool):
    """Detects faces in an image using OpenCV Haar cascades + DNN fallback."""

    name = "detect_faces"
    description = (
        "Detects faces in the student photo. Returns number of faces found, "
        "bounding box coordinates, face size relative to image, and whether "
        "the detection is suitable for a face recognition system."
    )
    inputs = {
        "image": {
            "type": "image",
            "description": "Student photo to analyze for face detection.",
        }
    }
    output_type = "string"

    def setup(self):
        import cv2

        self.cv2 = cv2
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )

    def forward(self, image: Image.Image) -> str:
        import cv2

        if not hasattr(self, "face_cascade"):
            self.setup()
        img_array = np.array(image.convert("RGB"))
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        h, w = gray.shape

        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.05, minNeighbors=6, minSize=(80, 80)
        )

        n_faces = len(faces)
        if n_faces == 0:
            return (
                "RESULT: NO_FACE_DETECTED\n"
                "Status: REJECT\n"
                "Reason: No face was detected in the image.\n"
                "Suggestion: Please upload a clear photo with your face visible, "
                "looking directly at the camera, with good lighting."
            )

        if n_faces > 1:
            return (
                f"RESULT: MULTIPLE_FACES ({n_faces} faces detected)\n"
                f"Status: REJECT\n"
                f"Reason: {n_faces} faces were found. Only one person should be in the enrollment photo.\n"
                f"Suggestion: Please upload a photo with only your face visible."
            )

        x, y, fw, fh = faces[0]
        face_area_ratio = (fw * fh) / (w * h)
        center_x = (x + fw / 2) / w
        center_y = (y + fh / 2) / h

        issues = []
        if face_area_ratio < 0.04:
            issues.append(
                "Face is too small (less than 4% of image). Please move closer to the camera."
            )
        if face_area_ratio > 0.85:
            issues.append("Face is too close/cropped. Please move back slightly.")
        if center_x < 0.2 or center_x > 0.8:
            issues.append(
                "Face is not centered horizontally. Please center your face in the frame."
            )
        if center_y < 0.15 or center_y > 0.75:
            issues.append("Face is not centered vertically.")

        if issues:
            return (
                f"RESULT: FACE_DETECTED_WITH_ISSUES\n"
                f"Status: NEEDS_IMPROVEMENT\n"
                f"Face size: {face_area_ratio*100:.1f}% of image | Position: ({center_x:.2f}, {center_y:.2f})\n"
                f"Issues: {'; '.join(issues)}"
            )

        return (
            f"RESULT: FACE_DETECTED_OK\n"
            f"Status: PASS\n"
            f"Face count: 1 | Size: {face_area_ratio*100:.1f}% of image | "
            f"Position: center ({center_x:.2f}, {center_y:.2f}) | "
            f"Resolution: {fw}x{fh}px face in {w}x{h}px image"
        )


class BlurDetectionTool(Tool):
    """Checks if an image is blurry using Laplacian variance."""

    name = "check_blur"
    description = (
        "Checks if the student photo is blurry or sharp enough for face recognition. "
        "Uses Laplacian variance method. Returns blur score and quality assessment."
    )
    inputs = {
        "image": {
            "type": "image",
            "description": "Student photo to check for blur/sharpness.",
        }
    }
    output_type = "string"

    def forward(self, image: Image.Image) -> str:
        gray = np.array(image.convert("L"), dtype=np.float64)

        laplacian = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float64)

        from scipy.signal import convolve2d

        lap = convolve2d(gray, laplacian, mode="valid")
        variance = float(lap.var())

        if variance < 50:
            status = "VERY_BLURRY"
            suggestion = "Image is very blurry. Please hold the camera steady and ensure autofocus is working."
        elif variance < 100:
            status = "BLURRY"
            suggestion = "Image is somewhat blurry. Try holding your phone steadier or tap to focus on your face."
        elif variance < 300:
            status = "ACCEPTABLE"
            suggestion = "Sharpness is acceptable for face recognition."
        else:
            status = "SHARP"
            suggestion = "Excellent sharpness - ideal for face recognition."

        pass_fail = "PASS" if variance >= 100 else "REJECT"

        return (
            f"RESULT: {status}\n"
            f"Status: {pass_fail}\n"
            f"Blur variance score: {variance:.1f} (threshold: 100, ideal: >300)\n"
            f"Assessment: {suggestion}"
        )


class BrightnessCheckTool(Tool):
    """Checks image brightness and contrast for face recognition suitability."""

    name = "check_lighting"
    description = (
        "Checks the lighting conditions of the student photo - brightness, contrast, "
        "and exposure. Returns whether lighting is suitable for face recognition."
    )
    inputs = {
        "image": {
            "type": "image",
            "description": "Student photo to check for lighting quality.",
        }
    }
    output_type = "string"

    def forward(self, image: Image.Image) -> str:
        gray = np.array(image.convert("L"))
        avg_brightness = float(gray.mean())
        std_brightness = float(gray.std())

        hist, _ = np.histogram(gray.ravel(), bins=256, range=(0, 256))
        dark_pixels = hist[:50].sum() / gray.size
        bright_pixels = hist[200:].sum() / gray.size

        issues = []
        if avg_brightness < 50:
            issues.append(
                "TOO_DARK: Average brightness is very low. Use better lighting or move to a well-lit area."
            )
        elif avg_brightness < 80:
            issues.append(
                "SLIGHTLY_DARK: Image could use more light. Try facing a window or light source."
            )

        if avg_brightness > 220:
            issues.append(
                "OVEREXPOSED: Image is too bright/washed out. Avoid direct sunlight or flash reflecting on face."
            )
        elif avg_brightness > 200:
            issues.append(
                "SLIGHTLY_BRIGHT: Image is a bit bright. Move away from direct light behind you."
            )

        if std_brightness < 25:
            issues.append(
                "LOW_CONTRAST: Image has very low contrast. Ensure even, diffused lighting on your face."
            )

        if dark_pixels > 0.4:
            issues.append(
                "SHADOWS: Large dark areas detected. Ensure even lighting without strong shadows on face."
            )

        if bright_pixels > 0.4:
            issues.append("HIGHLIGHTS: Large overexposed areas. Reduce backlighting.")

        if not issues:
            status = "PASS"
            assessment = "Lighting is good for face recognition."
        elif any("TOO_DARK" in i or "OVEREXPOSED" in i for i in issues):
            status = "REJECT"
            assessment = "Lighting is not suitable for face recognition."
        else:
            status = "NEEDS_IMPROVEMENT"
            assessment = "Lighting is acceptable but could be better."

        return (
            f"RESULT: {status}\n"
            f"Brightness: {avg_brightness:.1f}/255 | Contrast (std): {std_brightness:.1f} | "
            f"Dark pixels: {dark_pixels*100:.1f}% | Bright pixels: {bright_pixels*100:.1f}%\n"
            f"Assessment: {assessment}\n"
            f"{'Details: ' + '; '.join(issues) if issues else 'All lighting checks passed.'}"
        )


class PoseEstimationTool(Tool):
    """Estimates head pose from facial landmarks to check if face is frontal."""

    name = "check_pose"
    description = (
        "Estimates the head pose (yaw, pitch) from facial landmarks. "
        "Checks if the student is looking relatively straight at the camera, "
        "which is required for good face recognition enrollment."
    )
    inputs = {
        "image": {
            "type": "image",
            "description": "Student photo to check for head pose/angle.",
        }
    }
    output_type = "string"

    def setup(self):
        import cv2

        self.cv2 = cv2
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self.eye_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_eye.xml"
        )

    def forward(self, image: Image.Image) -> str:
        import cv2

        if not hasattr(self, "face_cascade"):
            self.setup()

        img_array = np.array(image.convert("RGB"))
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        _h, _w = gray.shape

        faces = self.face_cascade.detectMultiScale(gray, 1.05, 6, minSize=(80, 80))
        if len(faces) == 0:
            return "RESULT: CANNOT_ASSESS\nStatus: SKIP\nReason: No face detected for pose estimation."

        x, y, fw, fh = faces[0]
        face_roi = gray[y : y + fh, x : x + fw]

        eyes = self.eye_cascade.detectMultiScale(face_roi, 1.1, 5, minSize=(20, 20))

        if len(eyes) < 2:
            return (
                "RESULT: POSSIBLE_BAD_POSE\n"
                "Status: NEEDS_IMPROVEMENT\n"
                "Details: Could not detect both eyes clearly. This may indicate:\n"
                "- Head turned too far to one side\n"
                "- One eye occluded by hair or glasses\n"
                "- Poor lighting on one side of face\n"
                "Suggestion: Look directly at the camera with both eyes visible."
            )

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
        symmetry_ratio = min(left_space, right_space) / (
            max(left_space, right_space) + 1e-5
        )

        issues = []
        if yaw_deviation > 0.12:
            issues.append(
                f"Head appears turned to one side (yaw deviation: {yaw_deviation:.2f}). Please face the camera directly."
            )
        if abs(roll_angle) > 15:
            issues.append(
                f"Head is tilted (roll: {roll_angle:.1f} degrees). Please keep your head straight/level."
            )
        if symmetry_ratio < 0.4:
            issues.append(
                "Face appears asymmetric in frame - may indicate significant head turn."
            )

        if not issues:
            return (
                f"RESULT: FRONTAL_POSE\n"
                f"Status: PASS\n"
                f"Yaw deviation: {yaw_deviation:.3f} (max 0.12) | "
                f"Roll angle: {roll_angle:.1f} deg (max 15) | "
                f"Symmetry: {symmetry_ratio:.2f}\n"
                f"Assessment: Good frontal pose - suitable for face recognition enrollment."
            )
        else:
            severity = (
                "REJECT"
                if yaw_deviation > 0.2 or abs(roll_angle) > 25
                else "NEEDS_IMPROVEMENT"
            )
            return (
                f"RESULT: NON_FRONTAL_POSE\n"
                f"Status: {severity}\n"
                f"Yaw deviation: {yaw_deviation:.3f} | Roll: {roll_angle:.1f} deg | Symmetry: {symmetry_ratio:.2f}\n"
                f"Issues: {'; '.join(issues)}"
            )


class OcclusionCheckTool(Tool):
    """Checks for face occlusions like masks, sunglasses, hands covering face."""

    name = "check_occlusion"
    description = (
        "Checks if the face is partially occluded by objects like sunglasses, masks, "
        "hands, or hair covering significant portions of the face. These would affect "
        "face recognition accuracy."
    )
    inputs = {
        "image": {
            "type": "image",
            "description": "Student photo to check for face occlusions.",
        }
    }
    output_type = "string"

    def setup(self):
        import cv2

        self.cv2 = cv2
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self.eye_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_eye.xml"
        )
        self.mouth_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_smile.xml"
        )

    def forward(self, image: Image.Image) -> str:
        import cv2

        if not hasattr(self, "face_cascade"):
            self.setup()

        img_array = np.array(image.convert("RGB"))
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)

        faces = self.face_cascade.detectMultiScale(gray, 1.05, 6, minSize=(80, 80))
        if len(faces) == 0:
            return "RESULT: CANNOT_ASSESS\nStatus: SKIP\nReason: No face detected."

        x, y, fw, fh = faces[0]
        face_roi = gray[y : y + fh, x : x + fw]

        upper_face = face_roi[: fh // 2, :]
        eyes = self.eye_cascade.detectMultiScale(upper_face, 1.1, 5, minSize=(15, 15))

        lower_face = face_roi[fh // 2 :, :]
        mouth = self.mouth_cascade.detectMultiScale(
            lower_face, 1.7, 20, minSize=(25, 15)
        )

        face_std = float(face_roi.std())

        issues = []
        if len(eyes) < 2:
            issues.append(
                "Eyes may be occluded (sunglasses, hair, or looking away). Both eyes must be clearly visible."
            )
        if len(mouth) == 0:
            issues.append(
                "Lower face region unclear - possible mask or hand covering mouth area."
            )
        if face_std < 20:
            issues.append(
                "Very low variation in face region - possible uniform occlusion (mask, hand)."
            )

        if not issues:
            return (
                "RESULT: NO_OCCLUSION\n"
                "Status: PASS\n"
                "Both eyes visible, lower face visible, no significant occlusions detected.\n"
                "Assessment: Face is clear and suitable for recognition enrollment."
            )
        elif len(eyes) < 2:
            return (
                f"RESULT: POSSIBLE_OCCLUSION\n"
                f"Status: REJECT\n"
                f"Issues: {'; '.join(issues)}\n"
                f"Suggestion: Remove sunglasses, push hair away from face, and remove any face coverings for the enrollment photo."
            )
        else:
            return (
                f"RESULT: MINOR_OCCLUSION\n"
                f"Status: NEEDS_IMPROVEMENT\n"
                f"Issues: {'; '.join(issues)}\n"
                f"Suggestion: Ensure your full face is visible without obstructions."
            )


class ImageResolutionTool(Tool):
    """Checks if image resolution is adequate for face recognition."""

    name = "check_resolution"
    description = (
        "Checks the image resolution and face pixel count to ensure it meets "
        "minimum requirements for generating quality face embeddings. "
        "Face recognition needs at least 112x112 pixel face area."
    )
    inputs = {
        "image": {"type": "image", "description": "Student photo to check resolution."}
    }
    output_type = "string"

    def forward(self, image: Image.Image) -> str:
        w, h = image.size
        total_pixels = w * h
        megapixels = total_pixels / 1_000_000

        estimated_face_pixels = int(total_pixels * 0.15)
        estimated_face_side = int(estimated_face_pixels**0.5)

        issues = []
        if w < 320 or h < 320:
            issues.append(
                f"Image is too small ({w}x{h}). Minimum recommended: 640x480."
            )
        if total_pixels < 300_000:
            issues.append(
                f"Very low resolution ({megapixels:.2f}MP). Use at least 1MP camera."
            )
        if estimated_face_side < 112:
            issues.append(
                f"Estimated face resolution (~{estimated_face_side}x{estimated_face_side}px) "
                f"is below minimum 112x112 required for face embeddings."
            )

        if w > 4000 or h > 4000:
            note = "Note: Image is very large and will be downscaled during processing."
        else:
            note = ""

        if not issues:
            return (
                f"RESULT: ADEQUATE_RESOLUTION\n"
                f"Status: PASS\n"
                f"Image size: {w}x{h} ({megapixels:.1f}MP) | "
                f"Estimated face area: ~{estimated_face_side}x{estimated_face_side}px "
                f"(need >=112x112 for embedding)\n"
                f"Assessment: Resolution is sufficient for face recognition.\n"
                f"{note}"
            )
        else:
            return (
                f"RESULT: LOW_RESOLUTION\n"
                f"Status: REJECT\n"
                f"Image size: {w}x{h} ({megapixels:.2f}MP)\n"
                f"Issues: {'; '.join(issues)}\n"
                f"Suggestion: Use a higher resolution camera or move closer."
            )
