"""
Enrollment Pipeline - Core Logic
=================================
Orchestrates the complete student enrollment workflow from photo upload
to FAISS index update. Provides both single and batch processing modes.
"""

import json
import logging
import os

# Import face quality tools from the face-quality-agent
import sys
from dataclasses import dataclass
from datetime import datetime

from PIL import Image

sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'smart-attendance-face-quality-agent'))

try:
    from tools import (
        BlurDetectionTool,
        BrightnessCheckTool,
        FaceDetectionTool,
        ImageResolutionTool,
        OcclusionCheckTool,
        PoseEstimationTool,
    )
    FACE_QUALITY_AVAILABLE = True
except ImportError:
    FACE_QUALITY_AVAILABLE = False
    logging.warning("Face quality tools not available. Quality checks will be limited.")


@dataclass
class EnrollmentResult:
    """Result of an enrollment attempt."""
    student_id: str
    success: bool
    stage: str  # Which stage completed/failed
    message: str
    photo_path: str | None = None
    face_crop_path: str | None = None
    aligned_face_path: str | None = None
    embedding_path: str | None = None
    quality_scores: dict | None = None
    error: str | None = None


@dataclass
class QualityCheckResult:
    """Result of photo quality assessment."""
    passed: bool
    resolution_ok: bool
    face_detected: bool
    blur_ok: bool
    lighting_ok: bool
    pose_ok: bool
    occlusion_ok: bool
    scores: dict[str, float]
    issues: list[str]


class EnrollmentPipeline:
    """
    Complete enrollment pipeline orchestrator.
    
    Stages:
    1. Photo validation
    2. Face detection
    3. Quality assessment
    4. Face alignment
    5. Embedding extraction
    6. FAISS index update
    7. Enrollment verification
    """
    
    def __init__(
        self,
        data_dir: str = "data",
        model_path: str = "models/w600k_mbf.onnx",
        min_face_size: int = 80,
        min_blur_score: float = 100.0,
        use_quality_agent: bool = True,
    ):
        """
        Initialize the enrollment pipeline.
        
        Args:
            data_dir: Base directory for data storage
            model_path: Path to MobileFaceNet ONNX model
            min_face_size: Minimum face size in pixels
            min_blur_score: Minimum Laplacian variance for sharpness
            use_quality_agent: Use face-quality-agent tools if available
        """
        self.data_dir = data_dir
        self.model_path = model_path
        self.min_face_size = min_face_size
        self.min_blur_score = min_blur_score
        self.use_quality_agent = use_quality_agent and FACE_QUALITY_AVAILABLE
        
        # Create directories
        self.enrollment_photos_dir = os.path.join(data_dir, "enrollment_photos")
        self.face_crops_dir = os.path.join(data_dir, "face_crops")
        self.aligned_faces_dir = os.path.join(data_dir, "aligned_faces")
        self.embeddings_dir = os.path.join(data_dir, "embeddings")
        self.augmented_dir = os.path.join(data_dir, "augmented")
        
        for d in [
            self.enrollment_photos_dir,
            self.face_crops_dir,
            self.aligned_faces_dir,
            self.embeddings_dir,
            self.augmented_dir,
        ]:
            os.makedirs(d, exist_ok=True)
        
        # Initialize quality tools if available
        if self.use_quality_agent:
            self._init_quality_tools()
        
        # Setup logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
    
    def _init_quality_tools(self):
        """Initialize face quality assessment tools."""
        try:
            self.face_detection_tool = FaceDetectionTool()
            self.face_detection_tool.setup()
            
            self.blur_tool = BlurDetectionTool()
            self.brightness_tool = BrightnessCheckTool()
            self.pose_tool = PoseEstimationTool()
            self.pose_tool.setup()
            self.occlusion_tool = OcclusionCheckTool()
            self.occlusion_tool.setup()
            self.resolution_tool = ImageResolutionTool()
            
            self.logger.info("Face quality tools initialized successfully")
        except Exception as e:
            self.logger.warning(f"Failed to initialize quality tools: {e}")
            self.use_quality_agent = False
    
    def check_photo_quality(self, image: Image.Image) -> QualityCheckResult:
        """
        Comprehensive photo quality check using face-quality-agent tools.
        
        Args:
            image: PIL Image to check
            
        Returns:
            QualityCheckResult with detailed assessment
        """
        issues = []
        scores = {}
        
        if not self.use_quality_agent:
            # Fallback to basic checks
            w, h = image.size
            resolution_ok = w >= 320 and h >= 240
            if not resolution_ok:
                issues.append(f"Resolution too low: {w}x{h}")
            
            return QualityCheckResult(
                passed=resolution_ok,
                resolution_ok=resolution_ok,
                face_detected=True,  # Assume true, will be checked in detection stage
                blur_ok=True,
                lighting_ok=True,
                pose_ok=True,
                occlusion_ok=True,
                scores={"resolution": f"{w}x{h}"},
                issues=issues,
            )
        
        # Use face-quality-agent tools
        try:
            # 1. Resolution check
            resolution_result = self.resolution_tool.forward(image)
            resolution_ok = "PASS" in resolution_result
            if not resolution_ok:
                issues.append("Resolution inadequate")
            scores["resolution"] = resolution_result
            
            # 2. Face detection
            face_result = self.face_detection_tool.forward(image)
            face_detected = "FACE_DETECTED_OK" in face_result or "PASS" in face_result
            if not face_detected:
                issues.append("Face detection failed")
            scores["face_detection"] = face_result
            
            # 3. Blur check
            blur_result = self.blur_tool.forward(image)
            blur_ok = "PASS" in blur_result
            if not blur_ok:
                issues.append("Image is blurry")
            scores["blur"] = blur_result
            
            # 4. Lighting check
            lighting_result = self.brightness_tool.forward(image)
            lighting_ok = "PASS" in lighting_result
            if not lighting_ok:
                issues.append("Lighting issues detected")
            scores["lighting"] = lighting_result
            
            # 5. Pose check
            pose_result = self.pose_tool.forward(image)
            pose_ok = "PASS" in pose_result or "FRONTAL_POSE" in pose_result
            if not pose_ok:
                issues.append("Non-frontal pose detected")
            scores["pose"] = pose_result
            
            # 6. Occlusion check
            occlusion_result = self.occlusion_tool.forward(image)
            occlusion_ok = "PASS" in occlusion_result or "NO_OCCLUSION" in occlusion_result
            if not occlusion_ok:
                issues.append("Face occlusion detected")
            scores["occlusion"] = occlusion_result
            
            # Overall pass/fail
            passed = all([
                resolution_ok,
                face_detected,
                blur_ok,
                lighting_ok,
                pose_ok,
                occlusion_ok,
            ])
            
            return QualityCheckResult(
                passed=passed,
                resolution_ok=resolution_ok,
                face_detected=face_detected,
                blur_ok=blur_ok,
                lighting_ok=lighting_ok,
                pose_ok=pose_ok,
                occlusion_ok=occlusion_ok,
                scores=scores,
                issues=issues,
            )
            
        except Exception as e:
            self.logger.error(f"Quality check error: {e}")
            return QualityCheckResult(
                passed=False,
                resolution_ok=False,
                face_detected=False,
                blur_ok=False,
                lighting_ok=False,
                pose_ok=False,
                occlusion_ok=False,
                scores={},
                issues=[f"Quality check failed: {e!s}"],
            )
    
    def enroll_student(
        self,
        student_id: str,
        photo_path: str,
        student_name: str | None = None,
        section: str | None = None,
        branch: str | None = None,
        skip_quality_check: bool = False,
        generate_variants: bool = False,
    ) -> EnrollmentResult:
        """
        Enroll a single student through the complete pipeline.
        
        Args:
            student_id: Unique student identifier
            photo_path: Path to enrollment photo
            student_name: Student's full name
            section: Section (e.g., "AIML-3-A")
            branch: Branch (e.g., "AIML")
            skip_quality_check: Skip quality assessment
            generate_variants: Generate augmented variants
            
        Returns:
            EnrollmentResult with status and paths
        """
        self.logger.info(f"Starting enrollment for {student_id}")
        
        try:
            result = None
            for _ in [1]:  # Mock loop to allow early breaking
                # Stage 1: Load and validate photo
                if not os.path.exists(photo_path):
                    result = EnrollmentResult(
                        student_id=student_id,
                        success=False,
                        stage="photo_validation",
                        message="Photo file not found",
                        error=f"File not found: {photo_path}",
                    )
                    break
                
                image = Image.open(photo_path).convert('RGB')
                w, h = image.size
                
                self.logger.info(f"Photo loaded: {w}x{h}")
                
                # Stage 2: Quality check
                if not skip_quality_check:
                    quality_result = self.check_photo_quality(image)
                    
                    if not quality_result.passed:
                        result = EnrollmentResult(
                            student_id=student_id,
                            success=False,
                            stage="quality_check",
                            message=f"Quality check failed: {', '.join(quality_result.issues)}",
                            quality_scores=quality_result.scores,
                            error="Photo quality insufficient",
                        )
                        break
                    
                    self.logger.info("Quality check passed")
                
                # Stage 3: Face detection (using tools from tools.py)
                from tools import DetectEnrollmentFaceTool
                detect_tool = DetectEnrollmentFaceTool()
                detect_tool.setup()
                
                # Save to enrollment photos
                saved_photo_path = os.path.join(
                    self.enrollment_photos_dir,
                    f"{student_id}_portrait.jpg"
                )
                image.save(saved_photo_path, quality=95)
                
                detect_result = detect_tool.forward(
                    saved_photo_path,
                    min_face_size=self.min_face_size,
                    save_crop=True,
                    output_dir=self.face_crops_dir,
                )
                
                if "[FAIL]" in detect_result:
                    result = EnrollmentResult(
                        student_id=student_id,
                        success=False,
                        stage="face_detection",
                        message="Face detection failed",
                        photo_path=saved_photo_path,
                        error=detect_result,
                    )
                    break
                
                # Find face crop
                face_crop_path = os.path.join(
                    self.face_crops_dir,
                    f"{student_id}_portrait_face.jpg"
                )
                
                if not os.path.exists(face_crop_path):
                    face_crop_path = saved_photo_path
                
                self.logger.info("Face detected and cropped")
                
                # Stage 4: Face alignment
                from tools import AlignFaceTool
                align_tool = AlignFaceTool()
                align_tool.setup()
                
                aligned_path = os.path.join(
                    self.aligned_faces_dir,
                    f"{student_id}_aligned.jpg"
                )
                
                align_result = align_tool.forward(
                    face_crop_path,
                    output_size=112,
                    output_path=aligned_path,
                )
                
                if "[FAIL]" in align_result or not os.path.exists(aligned_path):
                    result = EnrollmentResult(
                        student_id=student_id,
                        success=False,
                        stage="face_alignment",
                        message="Face alignment failed",
                        photo_path=saved_photo_path,
                        face_crop_path=face_crop_path,
                        error=align_result,
                    )
                    break
                
                self.logger.info("Face aligned")
                
                # Stage 5: Embedding extraction
                from tools import ExtractEmbeddingTool
                embed_tool = ExtractEmbeddingTool()
                embed_tool.setup(self.model_path)
                
                embed_result = embed_tool.forward(
                    aligned_path,
                    model_path=self.model_path,
                    normalize=True,
                )
                
                embedding_path = os.path.join(
                    self.embeddings_dir,
                    f"{student_id}_aligned.npy"
                )
                
                if "[FAIL]" in embed_result or not os.path.exists(embedding_path):
                    result = EnrollmentResult(
                        student_id=student_id,
                        success=False,
                        stage="embedding_extraction",
                        message="Embedding extraction failed",
                        photo_path=saved_photo_path,
                        face_crop_path=face_crop_path,
                        aligned_face_path=aligned_path,
                        error=embed_result,
                    )
                    break
                
                self.logger.info("Embedding extracted")
                
                # Stage 6: Generate variants (optional)
                if generate_variants:
                    from tools import GenerateAugmentationsTool
                    aug_tool = GenerateAugmentationsTool()
                    aug_tool.forward(
                        aligned_path,
                        num_variants=5,
                        augmentation_types="brightness,contrast,blur",
                        output_dir=self.augmented_dir,
                    )
                    self.logger.info("Augmentation variants generated")
                
                # Stage 7: Update FAISS index
                from tools import UpdateFAISSIndexTool
                faiss_tool = UpdateFAISSIndexTool()
                
                faiss_result = faiss_tool.forward(
                    student_id=student_id,
                    embedding_path=embedding_path,
                    student_name=student_name or student_id,
                    section=section or "Unknown",
                )
                
                if "[FAIL]" in faiss_result or "[WARN]" in faiss_result:
                    result = EnrollmentResult(
                        student_id=student_id,
                        success=False,
                        stage="faiss_update",
                        message="FAISS index update failed",
                        photo_path=saved_photo_path,
                        face_crop_path=face_crop_path,
                        aligned_face_path=aligned_path,
                        embedding_path=embedding_path,
                        error=faiss_result,
                    )
                    break
                
                self.logger.info("FAISS index updated")
                
                # Stage 8: Verify enrollment
                from tools import VerifyEnrollmentTool
                verify_tool = VerifyEnrollmentTool()
                
                verify_result = verify_tool.forward(
                    student_id=student_id,
                    embedding_path=embedding_path,
                )
                
                verification_passed = "[SUCCESS]" in verify_result
                
                if not verification_passed:
                    self.logger.warning(f"Verification failed for {student_id}")
                
                self.logger.info(f"Enrollment complete for {student_id}")
                
                result = EnrollmentResult(
                    student_id=student_id,
                    success=True,
                    stage="completed",
                    message=f"Successfully enrolled {student_name or student_id}",
                    photo_path=saved_photo_path,
                    face_crop_path=face_crop_path,
                    aligned_face_path=aligned_path,
                    embedding_path=embedding_path,
                )
            return result
            
        except Exception as e:
            self.logger.error(f"Enrollment error for {student_id}: {e}")
            return EnrollmentResult(
                student_id=student_id,
                success=False,
                stage="exception",
                message=f"Unexpected error: {e!s}",
                error=str(e),
            )
    
    def batch_enroll(
        self,
        students: list[dict],
        skip_quality_check: bool = False,
        generate_variants: bool = False,
        continue_on_error: bool = True,
    ) -> dict:
        """
        Batch enroll multiple students.
        
        Args:
            students: List of dicts with student_id, photo_path, name, section
            skip_quality_check: Skip quality checks for speed
            generate_variants: Generate augmented variants
            continue_on_error: Continue processing if one student fails
            
        Returns:
            Dict with summary and detailed results
        """
        results = {
            "total": len(students),
            "success": 0,
            "failed": 0,
            "details": [],
            "start_time": datetime.now().isoformat(),
        }
        
        for i, student in enumerate(students, 1):
            self.logger.info(f"Processing {i}/{len(students)}: {student.get('student_id')}")
            
            result = self.enroll_student(
                student_id=student.get("student_id", f"UNKNOWN_{i}"),
                photo_path=student.get("photo_path", ""),
                student_name=student.get("name"),
                section=student.get("section"),
                branch=student.get("branch"),
                skip_quality_check=skip_quality_check,
                generate_variants=generate_variants,
            )
            
            if result.success:
                results["success"] += 1
            else:
                results["failed"] += 1
                if not continue_on_error:
                    self.logger.error(f"Stopping batch due to error: {result.error}")
                    break
            
            results["details"].append({
                "student_id": result.student_id,
                "success": result.success,
                "stage": result.stage,
                "message": result.message,
                "error": result.error,
            })
        
        results["end_time"] = datetime.now().isoformat()
        
        self.logger.info(
            f"Batch enrollment complete: {results['success']}/{results['total']} successful"
        )
        
        return results
    
    def get_enrollment_stats(self) -> dict:
        """Get enrollment statistics."""
        stats = {
            "enrollment_photos": len(os.listdir(self.enrollment_photos_dir)) if os.path.exists(self.enrollment_photos_dir) else 0,
            "face_crops": len(os.listdir(self.face_crops_dir)) if os.path.exists(self.face_crops_dir) else 0,
            "aligned_faces": len(os.listdir(self.aligned_faces_dir)) if os.path.exists(self.aligned_faces_dir) else 0,
            "embeddings": len(os.listdir(self.embeddings_dir)) if os.path.exists(self.embeddings_dir) else 0,
            "augmented": len(os.listdir(self.augmented_dir)) if os.path.exists(self.augmented_dir) else 0,
        }
        
        # Check FAISS index
        index_path = os.path.join(self.data_dir, "faiss_index.bin")
        map_path = os.path.join(self.data_dir, "student_map.json")
        
        if os.path.exists(index_path):
            try:
                import faiss
                index = faiss.read_index(index_path)
                stats["faiss_vectors"] = index.ntotal
            except Exception:
                stats["faiss_vectors"] = 0
        else:
            stats["faiss_vectors"] = 0
        
        if os.path.exists(map_path):
            try:
                with open(map_path) as f:
                    student_map = json.load(f)
                stats["faiss_students"] = len(student_map.get("students", []))
            except Exception:
                stats["faiss_students"] = 0
        else:
            stats["faiss_students"] = 0
        
        return stats
