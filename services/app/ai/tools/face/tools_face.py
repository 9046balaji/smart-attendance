import hashlib
import json
import os

import numpy as np
from PIL import Image
from smolagents import Tool

# ═══════════════════════════════════════════════════════════════════════════════
# Tool 3: Photo Upload
# ═══════════════════════════════════════════════════════════════════════════════


class UploadPhotoTool(Tool):
    """Handle student photo upload and validation."""

    name = "upload_photo"
    description = """Process a student photo for enrollment.
    Validates format (JPEG/PNG), resolution, and basic properties.
    Returns photo metadata and path for further processing."""
    inputs = {
        "student_id": {
            "type": "string",
            "description": "Student ID to associate with this photo.",
        },
        "photo_path": {
            "type": "string",
            "description": "Path to the photo file (JPEG or PNG).",
        },
        "photo_type": {
            "type": "string",
            "description": "Type of photo: 'portrait' (enrollment), 'classroom' (captured), or 'variant' (augmented). Default: 'portrait'.",
            "nullable": True,
        },
        "output_dir": {
            "type": "string",
            "description": "Directory to save processed photos. Default: 'data/enrollment_photos/'.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self,
        student_id: str,
        photo_path: str,
        photo_type: str = "portrait",
        output_dir: str = "",
    ) -> str:
        from app.ai.utils.validators import validate_safe_path
        try:
            resolved_photo = validate_safe_path(photo_path, "photo")
            photo_path = str(resolved_photo)
            if output_dir:
                resolved_out = validate_safe_path(output_dir, "output directory")
                output_dir = str(resolved_out)
        except Exception as e:
            return f"[FAIL] Path validation failed: {e!s}"

        if not student_id:
            return "Student ID is required"

        if not os.path.exists(photo_path):
            return f"Photo not found: {photo_path}"

        output_dir = output_dir or "data/enrollment_photos"
        photo_type = photo_type or "portrait"

        try:
            # Load image
            img = Image.open(photo_path)
            w, h = img.size
            fmt = img.format or "UNKNOWN"
            mode = img.mode

            # Validate format
            if fmt.upper() not in ["JPEG", "PNG", "JPG"]:
                return f"Unsupported format: {fmt}. Use JPEG or PNG."

            # Validate resolution
            if w < 320 or h < 240:
                return f"Resolution too low: {w}x{h}. Minimum: 320x240."

            # Calculate hash for deduplication
            img_array = np.array(img)
            photo_hash = hashlib.md5(img_array.tobytes(), usedforsecurity=False).hexdigest()[:16]

            # Save to output directory
            os.makedirs(output_dir, exist_ok=True)
            ext = "jpg" if fmt.upper() in ["JPEG", "JPG"] else "png"
            filename = f"{student_id}_{photo_type}_{photo_hash}.{ext}"
            output_path = os.path.join(output_dir, filename)

            # Convert RGBA to RGB if needed
            if mode == "RGBA":
                background = Image.new("RGB", img.size, (255, 255, 255))
                background.paste(img, mask=img.split()[3])
                img = background

            img.save(output_path, quality=95 if ext == "jpg" else None)

            return (
                f"[SUCCESS] Photo uploaded\n\n"
                f"- Student ID: {student_id}\n"
                f"- Photo type: {photo_type}\n"
                f"- Resolution: {w}x{h} pixels\n"
                f"- Format: {fmt}\n"
                f"- Hash: {photo_hash}\n"
                f"- Saved to: `{output_path}`\n\n"
                f"Next step: Use detect_enrollment_face to detect and validate the face."
            )

        except Exception as e:
            return f"Error processing photo: {e!s}"


# ═══════════════════════════════════════════════════════════════════════════════
# Tool 4: Face Detection for Enrollment
# ═══════════════════════════════════════════════════════════════════════════════


class DetectEnrollmentFaceTool(Tool):
    """Detect and validate face in enrollment photo."""

    name = "detect_enrollment_face"
    description = """Detect face(s) in a student enrollment photo using SCRFD or Haar cascades.
    Validates: exactly one face, face size, position, and framing.
    Returns bounding box coordinates and face crop for further processing."""
    inputs = {
        "photo_path": {
            "type": "string",
            "description": "Path to the enrollment photo.",
        },
        "min_face_size": {
            "type": "integer",
            "description": "Minimum face size in pixels. Default: 80.",
            "nullable": True,
        },
        "save_crop": {
            "type": "boolean",
            "description": "Save cropped face to file. Default: true.",
            "nullable": True,
        },
        "output_dir": {
            "type": "string",
            "description": "Directory to save face crops. Default: 'data/face_crops/'.",
            "nullable": True,
        },
    }
    output_type = "string"

    def setup(self, detector_path: str = ""):
        import cv2
        self.cv2 = cv2
        self.face_aligner = None
        paths_to_check = [
            detector_path,
            "models/scrfd_2.5g_bnkps.onnx",
            "models/det_500m.onnx",
            "../models/scrfd_2.5g_bnkps.onnx",
            "../models/det_500m.onnx"
        ]
        resolved_path = None
        for p in paths_to_check:
            if p and os.path.exists(p):
                resolved_path = p
                break
        try:
            from .face_processor import SCRFD_AVAILABLE, FaceAligner
            if SCRFD_AVAILABLE and resolved_path:
                self.face_aligner = FaceAligner(model_path=resolved_path)
                print(f"DetectEnrollmentFaceTool initialized with SCRFD: {resolved_path}")
        except Exception as e:
            print(f"Failed to load FaceAligner with SCRFD: {e}")

        if self.face_aligner is None:
            self.face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            )

    def forward(
        self,
        photo_path: str,
        min_face_size: int = 80,
        save_crop: bool = True,
        output_dir: str = "",
    ) -> str:
        import cv2

        if not hasattr(self, "face_cascade") and not hasattr(self, "face_aligner"):
            self.setup()

        if not os.path.exists(photo_path):
            return f"Photo not found: {photo_path}"

        min_face_size = min_face_size or 80
        output_dir = output_dir or "data/face_crops"

        try:
            # Load image
            img = Image.open(photo_path)
            img_array = np.array(img.convert("RGB"))
            h, w = img_array.shape[:2]

            # Detect faces
            if getattr(self, "face_aligner", None) is not None and self.face_aligner.scrfd_detector is not None:
                # SCRFD detector expects BGR
                bgr_image = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
                detected = self.face_aligner.scrfd_detector.detect(
                    bgr_image, conf_threshold=0.5, nms_threshold=0.4
                )
                faces = []
                for f in detected:
                    box = f.bbox.astype(int)
                    x1, y1, x2, y2 = box
                    x1 = max(0, x1)
                    y1 = max(0, y1)
                    x2 = min(w, x2)
                    y2 = min(h, y2)
                    faces.append([x1, y1, x2 - x1, y2 - y1])
            else:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
                faces = self.face_cascade.detectMultiScale(
                    gray,
                    scaleFactor=1.05,
                    minNeighbors=6,
                    minSize=(min_face_size, min_face_size),
                )

            if len(faces) == 0:
                return (
                    f"[FAIL] No face detected\n\n"
                    f"Photo: `{photo_path}`\n"
                    f"Resolution: {w}x{h}\n"
                    f"Minimum face size: {min_face_size}px\n\n"
                    f"Suggestions:\n"
                    f"  - Ensure the face is clearly visible\n"
                    f"  - Use front-facing photos\n"
                    f"  - Check lighting is adequate"
                )

            if len(faces) > 1:
                return (
                    f"[FAIL] Multiple faces detected: {len(faces)}\n\n"
                    f"Photo: `{photo_path}`\n"
                    f"Found {len(faces)} faces.\n\n"
                    f"Enrollment photos must contain exactly one person."
                )

            # Single face detected
            x, y, fw, fh = faces[0]
            face_area_ratio = (fw * fh) / (w * h)
            center_x = (x + fw / 2) / w
            center_y = (y + fh / 2) / h

            issues = []
            if face_area_ratio < 0.04:
                issues.append("Face is small relative to image (< 4%)")
            if face_area_ratio > 0.85:
                issues.append("Face is too close/cropped (> 85%)")

            # Save crop
            crop_path = ""
            if save_crop:
                os.makedirs(output_dir, exist_ok=True)
                base_name = os.path.splitext(os.path.basename(photo_path))[0]
                crop_path = os.path.join(output_dir, f"{base_name}_face.jpg")
                face_crop = img_array[y : y + fh, x : x + fw]
                cv2.imwrite(crop_path, cv2.cvtColor(face_crop, cv2.COLOR_RGB2BGR))

            result = [
                "[SUCCESS] Face detected",
                "",
                "Face Info:",
                f"  - Position: ({x}, {y})",
                f"  - Size: {fw}x{fh} pixels",
                f"  - Area ratio: {face_area_ratio*100:.1f}% of image",
                f"  - Center: ({center_x:.2f}, {center_y:.2f})",
                "",
            ]

            if issues:
                result.append("Issues:")
                for issue in issues:
                    result.append(f"  - {issue}")
                result.append("")

            if crop_path:
                result.append(f"Face crop saved to: `{crop_path}`")
                result.append("")

            result.append(
                "Next step: Use assess_photo_quality to verify photo quality."
            )

            return "\n".join(result)

        except Exception as e:
            return f"Error detecting face: {e!s}"


# ═══════════════════════════════════════════════════════════════════════════════
# Tool 5: Photo Quality Assessment
# ═══════════════════════════════════════════════════════════════════════════════


class AssessPhotoQualityTool(Tool):
    """Assess face photo quality using FIQA metrics."""

    name = "assess_photo_quality"
    description = """Assess the quality of a face photo for enrollment using FIQA metrics.
    Checks: blur/sharpness, lighting, pose, occlusion, and resolution.
    Returns quality score and pass/fail verdict for each metric."""
    inputs = {
        "photo_path": {
            "type": "string",
            "description": "Path to the face photo or face crop.",
        },
        "min_blur_score": {
            "type": "number",
            "description": "Minimum Laplacian variance for sharpness. Default: 100.",
            "nullable": True,
        },
        "check_occlusion": {
            "type": "boolean",
            "description": "Check for face occlusions (sunglasses, masks). Default: true.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self, photo_path: str, min_blur_score: float = 100, check_occlusion: bool = True
    ) -> str:
        if not os.path.exists(photo_path):
            return f"Photo not found: {photo_path}"

        min_blur_score = min_blur_score or 100
        results = {}

        try:
            img = Image.open(photo_path)
            gray = np.array(img.convert("L"), dtype=np.float64)
            w, h = img.size

            # 1. Resolution check
            if w >= 640 and h >= 480:
                results["resolution"] = {
                    "status": "PASS",
                    "value": f"{w}x{h}",
                    "message": "Resolution adequate",
                }
            elif w >= 320 and h >= 240:
                results["resolution"] = {
                    "status": "WARN",
                    "value": f"{w}x{h}",
                    "message": "Resolution acceptable",
                }
            else:
                results["resolution"] = {
                    "status": "FAIL",
                    "value": f"{w}x{h}",
                    "message": "Resolution too low",
                }

            # 2. Blur check (Laplacian variance)
            from scipy.signal import convolve2d

            laplacian = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float64)
            lap = convolve2d(gray, laplacian, mode="valid")
            blur_score = float(lap.var())

            if blur_score >= 300:
                results["blur"] = {
                    "status": "PASS",
                    "value": f"{blur_score:.1f}",
                    "message": "Sharp",
                }
            elif blur_score >= min_blur_score:
                results["blur"] = {
                    "status": "PASS",
                    "value": f"{blur_score:.1f}",
                    "message": "Acceptable sharpness",
                }
            elif blur_score >= 50:
                results["blur"] = {
                    "status": "WARN",
                    "value": f"{blur_score:.1f}",
                    "message": "Slightly blurry",
                }
            else:
                results["blur"] = {
                    "status": "FAIL",
                    "value": f"{blur_score:.1f}",
                    "message": "Too blurry",
                }

            # 3. Lighting check
            avg_brightness = float(gray.mean())
            std_brightness = float(gray.std())

            if 80 <= avg_brightness <= 180 and std_brightness >= 30:
                results["lighting"] = {
                    "status": "PASS",
                    "value": f"{avg_brightness:.1f}",
                    "message": "Good lighting",
                }
            elif avg_brightness < 50:
                results["lighting"] = {
                    "status": "FAIL",
                    "value": f"{avg_brightness:.1f}",
                    "message": "Too dark",
                }
            elif avg_brightness > 220:
                results["lighting"] = {
                    "status": "FAIL",
                    "value": f"{avg_brightness:.1f}",
                    "message": "Overexposed",
                }
            else:
                results["lighting"] = {
                    "status": "WARN",
                    "value": f"{avg_brightness:.1f}",
                    "message": "Lighting could be better",
                }

            # 4. Pose estimation check
            try:
                from app.ai.tools.reporting.quality_tools import PoseEstimationTool
                pose_tool = PoseEstimationTool()
                pose_tool.setup()
                pose_res = pose_tool.forward(img)
                pose_status = "PASS"
                if "Status: PASS" in pose_res:
                    pose_status = "PASS"
                elif "Status: NEEDS_IMPROVEMENT" in pose_res:
                    pose_status = "WARN"
                else:
                    pose_status = "FAIL"
                
                lines = pose_res.split("\n")
                assessment_line = [line for line in lines if "Assessment:" in line or "Issues:" in line]
                msg = assessment_line[0] if assessment_line else "Pose checked"
                results["pose"] = {
                    "status": pose_status,
                    "value": pose_status,
                    "message": msg
                }
            except Exception as pe:
                results["pose"] = {
                    "status": "WARN",
                    "value": "ERROR",
                    "message": f"Could not check pose: {pe}"
                }

            # 5. Occlusion check
            if check_occlusion:
                try:
                    from app.ai.tools.reporting.quality_tools import OcclusionCheckTool
                    occl_tool = OcclusionCheckTool()
                    occl_tool.setup()
                    occl_res = occl_tool.forward(img)
                    occl_status = "PASS"
                    if "Status: PASS" in occl_res:
                        occl_status = "PASS"
                    elif "Status: NEEDS_IMPROVEMENT" in occl_res:
                        occl_status = "WARN"
                    else:
                        occl_status = "FAIL"
                        
                    lines = occl_res.split("\n")
                    assessment_line = [line for line in lines if "Assessment:" in line or "Issues:" in line]
                    msg = assessment_line[0] if assessment_line else "Occlusion checked"
                    results["occlusion"] = {
                        "status": occl_status,
                        "value": occl_status,
                        "message": msg
                    }
                except Exception as oe:
                    results["occlusion"] = {
                        "status": "WARN",
                        "value": "ERROR",
                        "message": f"Could not check occlusion: {oe}"
                    }

            # Compile report
            report = [
                "Photo Quality Assessment",
                "",
                f"Photo: `{photo_path}`",
                "",
            ]

            overall_pass = True
            for metric, data in results.items():
                icon = {"PASS": "[PASS]", "WARN": "[WARN]", "FAIL": "[FAIL]"}.get(
                    data["status"], "[?]"
                )
                report.append(
                    f"{icon} {metric.capitalize()}: {data['message']} (score: {data['value']})"
                )
                if data["status"] == "FAIL":
                    overall_pass = False

            report.append("")

            if overall_pass:
                report.append(
                    "[SUCCESS] OVERALL: PASSED - Photo is suitable for enrollment."
                )
                report.append(
                    "Next step: Use align_face to align the face for embedding extraction."
                )
            else:
                report.append("[FAIL] OVERALL: FAILED - Photo quality issues detected.")

            return "\n".join(report)

        except Exception as e:
            return f"Error assessing quality: {e!s}"


# ═══════════════════════════════════════════════════════════════════════════════
# Tool 6: Face Alignment
# ═══════════════════════════════════════════════════════════════════════════════


class AlignFaceTool(Tool):
    """Align face to canonical pose for embedding extraction."""

    name = "align_face"
    description = """Align a detected face to canonical pose (112x112 pixels).
    Uses facial landmarks to correct rotation and scale.
    Returns aligned face suitable for embedding extraction."""
    inputs = {
        "photo_path": {
            "type": "string",
            "description": "Path to the face photo or face crop.",
        },
        "output_size": {
            "type": "integer",
            "description": "Output size in pixels. Default: 112.",
            "nullable": True,
        },
        "output_path": {
            "type": "string",
            "description": "Path to save aligned face. Default: auto-generated.",
            "nullable": True,
        },
    }
    output_type = "string"

    # Canonical 5-point landmark positions for 112x112
    CANONICAL_LANDMARKS = np.array(
        [
            [38.2946, 51.6963],  # Left eye
            [73.5318, 51.5014],  # Right eye
            [56.0252, 71.7366],  # Nose tip
            [41.5493, 92.3655],  # Left mouth corner
            [70.7299, 92.2041],  # Right mouth corner
        ],
        dtype=np.float32,
    )

    def setup(self, detector_path: str = ""):
        import cv2
        self.cv2 = cv2
        self.face_aligner = None
        paths_to_check = [
            detector_path,
            "models/scrfd_2.5g_bnkps.onnx",
            "models/det_500m.onnx",
            "../models/scrfd_2.5g_bnkps.onnx",
            "../models/det_500m.onnx"
        ]
        resolved_path = None
        for p in paths_to_check:
            if p and os.path.exists(p):
                resolved_path = p
                break
        try:
            from .face_processor import SCRFD_AVAILABLE, FaceAligner
            if SCRFD_AVAILABLE and resolved_path:
                self.face_aligner = FaceAligner(model_path=resolved_path)
                print(f"AlignFaceTool initialized with SCRFD: {resolved_path}")
        except Exception as e:
            print(f"Failed to load FaceAligner with SCRFD: {e}")

        if self.face_aligner is None:
            self.face_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            )
            self.eye_cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades + "haarcascade_eye.xml"
            )

    def forward(
        self, photo_path: str, output_size: int = 112, output_path: str = ""
    ) -> str:
        import cv2

        if not hasattr(self, "face_cascade") and not hasattr(self, "face_aligner"):
            self.setup()

        if not os.path.exists(photo_path):
            return f"Photo not found: {photo_path}"

        output_size = output_size or 112

        try:
            img = Image.open(photo_path)
            img_array = np.array(img.convert("RGB"))
            h, w = img_array.shape[:2]

            aligned = None
            if getattr(self, "face_aligner", None) is not None and self.face_aligner.scrfd_detector is not None:
                aligned = self.face_aligner.align(img_array)
                if aligned is None:
                    return "[FAIL] No face detected for alignment (SCRFD)"
            else:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
                # Detect face
                faces = self.face_cascade.detectMultiScale(gray, 1.05, 6, minSize=(80, 80))
                if len(faces) == 0:
                    return "[FAIL] No face detected for alignment"

                x, y, fw, fh = faces[0]
                face_roi = gray[y : y + fh, x : x + fw]

                # Detect eyes for alignment
                eyes = self.eye_cascade.detectMultiScale(face_roi, 1.1, 5, minSize=(20, 20))

                if len(eyes) >= 2:
                    # Sort eyes by x position
                    eyes_sorted = sorted(eyes[:2], key=lambda e: e[0])
                    le = eyes_sorted[0]
                    re = eyes_sorted[1]

                    # Eye centers (relative to full image)
                    le_cx = x + le[0] + le[2] / 2
                    le_cy = y + le[1] + le[3] / 2
                    re_cx = x + re[0] + re[2] / 2
                    re_cy = y + re[1] + re[3] / 2

                    # Calculate rotation angle
                    angle = np.degrees(np.arctan2(re_cy - le_cy, re_cx - le_cx))

                    # Calculate scale and translation
                    eye_distance = np.sqrt((re_cx - le_cx) ** 2 + (re_cy - le_cy) ** 2)
                    desired_eye_distance = (
                        self.CANONICAL_LANDMARKS[1][0] - self.CANONICAL_LANDMARKS[0][0]
                    )
                    scale = desired_eye_distance / eye_distance

                    # Rotation center (between eyes)
                    center = ((le_cx + re_cx) / 2, (le_cy + re_cy) / 2)

                    # Get rotation matrix
                    M = cv2.getRotationMatrix2D(center, angle, scale)

                    # Adjust translation
                    target_eye_center_y = (
                        self.CANONICAL_LANDMARKS[0][1] + self.CANONICAL_LANDMARKS[1][1]
                    ) / 2
                    target_eye_center_x = (
                        self.CANONICAL_LANDMARKS[0][0] + self.CANONICAL_LANDMARKS[1][0]
                    ) / 2

                    M[0, 2] += target_eye_center_x - center[0]
                    M[1, 2] += target_eye_center_y - center[1]

                    # Apply transformation
                    aligned = cv2.warpAffine(
                        img_array, M, (output_size, output_size), flags=cv2.INTER_LINEAR
                    )
                else:
                    # Fallback: simple center crop and resize
                    cx, cy = x + fw / 2, y + fh / 2
                    crop_size = max(fw, fh) * 1.2
                    x1 = max(0, int(cx - crop_size / 2))
                    y1 = max(0, int(cy - crop_size / 2))
                    x2 = min(w, int(cx + crop_size / 2))
                    y2 = min(h, int(cy + crop_size / 2))

                    face_crop = img_array[y1:y2, x1:x2]
                    aligned = cv2.resize(face_crop, (output_size, output_size))

            # Save aligned face
            if not output_path:
                base_name = os.path.splitext(os.path.basename(photo_path))[0]
                output_dir = "data/aligned_faces"
                os.makedirs(output_dir, exist_ok=True)
                output_path = os.path.join(output_dir, f"{base_name}_aligned.jpg")

            cv2.imwrite(output_path, cv2.cvtColor(aligned, cv2.COLOR_RGB2BGR))

            return (
                f"[SUCCESS] Face aligned\n\n"
                f"- Input: `{photo_path}`\n"
                f"- Output size: {output_size}x{output_size} pixels\n"
                f"- Saved to: `{output_path}`\n\n"
                f"Next step: Use extract_embedding to generate the face embedding."
            )

        except Exception as e:
            return f"Error aligning face: {e!s}"


# ═══════════════════════════════════════════════════════════════════════════════
# Tool 7: Embedding Extraction
# ═══════════════════════════════════════════════════════════════════════════════


class ExtractEmbeddingTool(Tool):
    """Extract face embedding using MobileFaceNet."""

    name = "extract_embedding"
    description = """Extract a 512-dimensional face embedding from an aligned face image.
    Uses MobileFaceNet ONNX model for inference.
    Returns the embedding vector for FAISS index storage."""
    inputs = {
        "aligned_face_path": {
            "type": "string",
            "description": "Path to the aligned face image (112x112).",
        },
        "model_path": {
            "type": "string",
            "description": "Path to ONNX model. Default: 'models/w600k_mbf.onnx'.",
            "nullable": True,
        },
        "normalize": {
            "type": "boolean",
            "description": "L2 normalize the embedding. Default: true.",
            "nullable": True,
        },
    }
    output_type = "string"

    EMBEDDING_DIM = 512

    def setup(self, model_path: str = ""):
        # Intentionally does not build or hold a session.
        #
        # This used to construct a MobileFaceNetClient and call setup(), pinning
        # an ONNX session on the tool instance for the lifetime of the worker --
        # in a long-running API process, for a tool that may be invoked once.
        # It also swallowed load failures into `self.client = None`, which then
        # surfaced as a misleading "model not found" message.
        #
        # The session now comes from app.core.model_registry via get_client(),
        # which loads on demand and evicts it once it has been idle.
        self._model_path = model_path or None

    def forward(
        self, aligned_face_path: str, model_path: str = "", normalize: bool = True
    ) -> str:
        if not os.path.exists(aligned_face_path):
            return f"[FAIL] Aligned face not found: {aligned_face_path}"

        from app.ai.models.embeddings import DEFAULT_MODEL_PATH, get_client

        model_path = (
            model_path or getattr(self, "_model_path", None) or DEFAULT_MODEL_PATH
        )

        if not os.path.exists(model_path):
            return (
                f"[FAIL] ONNX model not found: {model_path}\n\n"
                f"Please ensure the MobileFaceNet model is available.\n"
                f"Download from InsightFace model zoo."
            )

        try:
            client = get_client(model_path)
            embedding = client.extract(aligned_face_path, normalize=normalize)

            # Save embedding
            output_dir = "data/embeddings"
            os.makedirs(output_dir, exist_ok=True)
            base_name = os.path.splitext(os.path.basename(aligned_face_path))[0]
            output_path = os.path.join(output_dir, f"{base_name}.npy")
            np.save(output_path, embedding)

            return (
                f"[SUCCESS] Embedding extracted\n\n"
                f"- Input: `{aligned_face_path}`\n"
                f"- Dimension: {len(embedding)}\n"
                f"- L2 norm: {np.linalg.norm(embedding):.4f}\n"
                f"- Saved to: `{output_path}`\n\n"
                f"Next step: Use update_faiss_index to add this embedding to the search index."
            )

        except Exception as e:
            return f"Error extracting embedding: {e!s}"


# ═══════════════════════════════════════════════════════════════════════════════
# Tool 8: Face Augmentation
# ═══════════════════════════════════════════════════════════════════════════════


class GenerateAugmentationsTool(Tool):
    """Generate augmented variants of a face for robust recognition."""

    name = "generate_augmentations"
    description = """Generate lighting, pose, and blur variants of an aligned face.
    Creates multiple embeddings per student for robust recognition under varying conditions.
    Returns paths to generated variants."""
    inputs = {
        "aligned_face_path": {
            "type": "string",
            "description": "Path to the aligned face image (112x112).",
        },
        "num_variants": {
            "type": "integer",
            "description": "Number of variants to generate. Default: 5.",
            "nullable": True,
        },
        "augmentation_types": {
            "type": "string",
            "description": "Comma-separated types: 'brightness,contrast,blur,noise'. Default: all.",
            "nullable": True,
        },
        "output_dir": {
            "type": "string",
            "description": "Directory to save variants. Default: 'data/augmented/'.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self,
        aligned_face_path: str,
        num_variants: int = 5,
        augmentation_types: str = "",
        output_dir: str = "",
    ) -> str:
        if not os.path.exists(aligned_face_path):
            return f"[FAIL] Aligned face not found: {aligned_face_path}"

        num_variants = num_variants or 5
        augmentation_types = augmentation_types or "brightness,contrast,blur,noise"
        output_dir = output_dir or "data/augmented"

        try:
            img = Image.open(aligned_face_path).convert("RGB")
            img_array = np.array(img, dtype=np.float32)

            os.makedirs(output_dir, exist_ok=True)
            base_name = os.path.splitext(os.path.basename(aligned_face_path))[0]

            variants = []

            # Generate augmentations
            types = [t.strip() for t in augmentation_types.split(",")]

            variant_idx = 0

            # Brightness variations
            if "brightness" in types and variant_idx < num_variants:
                for delta in [-30, -15, 15, 30]:
                    if variant_idx >= num_variants:
                        break
                    bright = np.clip(img_array + delta, 0, 255).astype(np.uint8)
                    path = os.path.join(output_dir, f"{base_name}_bright{delta}.jpg")
                    Image.fromarray(bright).save(path, quality=95)
                    variants.append(path)
                    variant_idx += 1

            # Contrast variations
            if "contrast" in types and variant_idx < num_variants:
                for factor in [0.8, 1.2]:
                    if variant_idx >= num_variants:
                        break
                    contrast = np.clip(
                        (img_array - 127.5) * factor + 127.5, 0, 255
                    ).astype(np.uint8)
                    path = os.path.join(output_dir, f"{base_name}_contrast{factor}.jpg")
                    Image.fromarray(contrast).save(path, quality=95)
                    variants.append(path)
                    variant_idx += 1

            # Blur variations (simulating motion blur)
            if "blur" in types and variant_idx < num_variants:
                from scipy.ndimage import gaussian_filter

                for sigma in [0.5, 1.0]:
                    if variant_idx >= num_variants:
                        break
                    blurred = gaussian_filter(img_array, sigma=(sigma, sigma, 0))
                    path = os.path.join(output_dir, f"{base_name}_blur{sigma}.jpg")
                    Image.fromarray(blurred.astype(np.uint8)).save(path, quality=95)
                    variants.append(path)
                    variant_idx += 1

            # Noise variations
            if "noise" in types and variant_idx < num_variants:
                for _ in range(min(2, num_variants - variant_idx)):
                    noise = np.random.normal(0, 10, img_array.shape)
                    noisy = np.clip(img_array + noise, 0, 255).astype(np.uint8)
                    path = os.path.join(
                        output_dir, f"{base_name}_noise{variant_idx}.jpg"
                    )
                    Image.fromarray(noisy).save(path, quality=95)
                    variants.append(path)
                    variant_idx += 1

            return (
                f"[SUCCESS] Generated {len(variants)} augmentation variants\n\n"
                f"- Input: `{aligned_face_path}`\n"
                f"- Output directory: `{output_dir}`\n"
                f"- Variants created:\n"
                + "\n".join([f"  - {v}" for v in variants[:10]])
                + (
                    f"\n  - ... and {len(variants) - 10} more"
                    if len(variants) > 10
                    else ""
                )
            )

        except Exception as e:
            return f"Error generating augmentations: {e!s}"


# ═══════════════════════════════════════════════════════════════════════════════
# Tool 9: FAISS Index Update
# ═══════════════════════════════════════════════════════════════════════════════


class UpdateFAISSIndexTool(Tool):
    """Update FAISS index with new student embedding."""

    name = "update_faiss_index"
    description = """Add a student embedding to the FAISS index.
    Updates both the index file (.bin) and student map (.json).
    Optionally publishes update to Redis for section index rebuild."""
    inputs = {
        "student_id": {"type": "string", "description": "Student ID to add."},
        "embedding_path": {
            "type": "string",
            "description": "Path to the .npy embedding file.",
        },
        "student_name": {
            "type": "string",
            "description": "Student name for the map.",
            "nullable": True,
        },
        "section": {
            "type": "string",
            "description": "Student section (e.g., 'AIML-3-A').",
            "nullable": True,
        },
        "index_path": {
            "type": "string",
            "description": "Path to FAISS index. Default: 'data/faiss_index.bin'.",
            "nullable": True,
        },
        "map_path": {
            "type": "string",
            "description": "Path to student map JSON. Default: 'data/student_map.json'.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self,
        student_id: str,
        embedding_path: str,
        student_name: str = "",
        section: str = "",
        index_path: str = "",
        map_path: str = "",
    ) -> str:
        if not student_id:
            return "[FAIL] Student ID is required"

        if not os.path.exists(embedding_path):
            return f"[FAIL] Embedding not found: {embedding_path}"

        index_path = index_path or "data/faiss_index.bin"
        map_path = map_path or "data/student_map.json"

        # Acquire a cross-process file lock before any read→modify→write
        # so concurrent enrollments cannot corrupt the index.
        lock_path = index_path + ".lock"
        try:
            from filelock import FileLock
            _lock = FileLock(lock_path, timeout=60)
        except ImportError:
            # filelock not installed — fall back to module-level threading lock
            import threading as _threading
            _lock = _threading.Lock()

        try:
            with _lock:
                import faiss

                # Load embedding
                embedding = np.load(embedding_path)
                embedding = embedding.reshape(1, -1).astype(np.float32)

                # Load or create index
                if os.path.exists(index_path):
                    index = faiss.read_index(index_path)
                    existing_count = index.ntotal
                else:
                    index = faiss.IndexFlatIP(512)  # 512-dim for MobileFaceNet
                    existing_count = 0

                # Load or create student map
                if os.path.exists(map_path):
                    with open(map_path) as f:
                        student_map = json.load(f)
                else:
                    student_map = {
                        "schema_version": 1,
                        "model": "w600k_mbf.onnx",
                        "embedding_dim": 512,
                        "students": [],
                    }

                # Check for duplicate
                existing_ids = {s.get("id") for s in student_map.get("students", [])}
                if student_id in existing_ids:
                    return f"[WARN] Student {student_id} already exists in index. Use rebuild to update."

                # Add embedding to index
                index.add(embedding)

                # Add to student map
                student_map["students"].append(
                    {
                        "id": student_id,
                        "name": student_name or student_id,
                        "section": section or "Unknown",
                    }
                )

                # Save index atomically via .new swap
                temp_index = index_path + ".new"
                faiss.write_index(index, temp_index)
                os.replace(temp_index, index_path)

                # Save student map atomically via .new swap
                temp_map = map_path + ".new"
                with open(temp_map, "w") as f:
                    json.dump(student_map, f, indent=2)
                os.replace(temp_map, map_path)

            return (
                f"[SUCCESS] FAISS index updated\n\n"
                f"- Student ID: {student_id}\n"
                f"- Name: {student_name or 'N/A'}\n"
                f"- Section: {section or 'N/A'}\n"
                f"- Index: {existing_count} -> {index.ntotal} vectors\n"
                f"- Index file: `{index_path}`\n"
                f"- Map file: `{map_path}`\n\n"
                f"Next step: Use verify_enrollment to confirm recognition works."
            )

        except ImportError:
            return "[FAIL] FAISS not installed. Run: pip install faiss-cpu"
        except Exception as e:
            return f"Error updating FAISS index: {e!s}"

