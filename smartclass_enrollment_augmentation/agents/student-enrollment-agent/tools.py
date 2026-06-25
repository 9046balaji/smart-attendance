"""
Student Enrollment Agent - Tools
================================
smolagents tools for complete student enrollment workflow:
- CSV import and validation
- Photo upload and face detection
- Quality assessment
- Face alignment and embedding extraction
- Augmentation and FAISS index updates
- Enrollment verification
"""

from tools_enrollment import BatchEnrollStudentsTool, ImportCSVTool
from tools_face import (
    AlignFaceTool,
    AssessPhotoQualityTool,
    DetectEnrollmentFaceTool,
    ExtractEmbeddingTool,
    GenerateAugmentationsTool,
    UpdateFAISSIndexTool,
    UploadPhotoTool,
)
from tools_reporting import GetEnrollmentStatusTool
from tools_validation import ValidateCSVFormatTool, VerifyEnrollmentTool

ALL_TOOLS = [
    ImportCSVTool,
    ValidateCSVFormatTool,
    UploadPhotoTool,
    DetectEnrollmentFaceTool,
    AssessPhotoQualityTool,
    AlignFaceTool,
    ExtractEmbeddingTool,
    GenerateAugmentationsTool,
    UpdateFAISSIndexTool,
    VerifyEnrollmentTool,
    BatchEnrollStudentsTool,
    GetEnrollmentStatusTool,
]
