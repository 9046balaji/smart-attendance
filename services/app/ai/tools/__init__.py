"""
app.ai.tools — Centralized tool exports.

All agent Tool classes are importable from this package, e.g.:
    from app.ai.tools import DetectEnrollmentFaceTool, UpdateFAISSIndexTool

This avoids circular imports and ensures enrollment_pipeline.py and any agent
factory that does `from app.ai.tools import X` works correctly.
"""

# ── Face processing tools ──────────────────────────────────────────────────────
from app.ai.tools.face.tools_face import (
    AlignFaceTool,
    AssessPhotoQualityTool,
    DetectEnrollmentFaceTool,
    ExtractEmbeddingTool,
    GenerateAugmentationsTool,
    UpdateFAISSIndexTool,
    UploadPhotoTool,
)

# ── FAISS lifecycle tools ──────────────────────────────────────────────────────
from app.ai.tools.face.faiss_tools import (
    BuildSectionIndexTool,
    CreateIndexTool,
    DiagnoseErrorTool,
    EncryptionStatusTool,
    EnrollStudentTool,
    EraseStudentTool,
    ErasureStatusTool,
    IndexInfoTool,
    IndexSearchTool,
    ListSectionIndicesTool,
    PublishIndexUpdateTool,
    RebuildIndexTool,
    ValidateIndexTool,
)

# ── FAISS backend sync tools ───────────────────────────────────────────────────
from app.ai.tools.face.faiss_backend_tools import (
    BackendStatusTool,
    ListStudentsTool,
    SyncFromBackendTool,
    SyncToBackendTool,
)

from app.ai.tools.enrollment.tools_enrollment import (
    BatchEnrollStudentsTool,
    ImportCSVTool,
)
from app.ai.tools.enrollment.macro_tools import ProcessSingleStudentTool

# ── Reporting / validation tools ───────────────────────────────────────────────
from app.ai.tools.reporting.tools_reporting import GetEnrollmentStatusTool
from app.ai.tools.reporting.tools_validation import (
    ValidateCSVFormatTool,
    VerifyEnrollmentTool,
)

# ── Photo quality tools ────────────────────────────────────────────────────────
from app.ai.tools.reporting.quality_tools import (
    BlurDetectionTool,
    BrightnessCheckTool,
    FaceDetectionTool,
    ImageResolutionTool,
    OcclusionCheckTool,
    PoseEstimationTool,
)
from app.ai.tools.reporting.macro_quality import RunAllQualityChecksTool

# ── Ops tools ──────────────────────────────────────────────────────────────────
from app.ai.tools.ops.cicd_pipeline import CICDPipelineTool
from app.ai.tools.ops.database import DatabaseMigrationTool
from app.ai.tools.ops.docker_compose import DockerComposeTool
from app.ai.tools.ops.edge_deployment import EdgeDeploymentTool
from app.ai.tools.ops.edge_metrics import EdgeNodeMetricsTool
from app.ai.tools.ops.environment import EnvironmentConfigTool
from app.ai.tools.ops.health_check import HealthCheckTool
from app.ai.tools.ops.prometheus import PrometheusQueryTool
from app.ai.tools.ops.troubleshooting import TroubleshootingTool

__all__ = [
    # Face
    "AlignFaceTool",
    "AssessPhotoQualityTool",
    "DetectEnrollmentFaceTool",
    "ExtractEmbeddingTool",
    "GenerateAugmentationsTool",
    "UpdateFAISSIndexTool",
    "UploadPhotoTool",
    # FAISS lifecycle
    "BuildSectionIndexTool",
    "CreateIndexTool",
    "DiagnoseErrorTool",
    "EncryptionStatusTool",
    "EnrollStudentTool",
    "EraseStudentTool",
    "ErasureStatusTool",
    "IndexInfoTool",
    "IndexSearchTool",
    "ListSectionIndicesTool",
    "PublishIndexUpdateTool",
    "RebuildIndexTool",
    "ValidateIndexTool",
    # FAISS backend sync
    "BackendStatusTool",
    "ListStudentsTool",
    "SyncFromBackendTool",
    "SyncToBackendTool",
    # Enrollment
    "BatchEnrollStudentsTool",
    "ImportCSVTool",
    "ProcessSingleStudentTool",
    # Reporting
    "GetEnrollmentStatusTool",
    "ValidateCSVFormatTool",
    "VerifyEnrollmentTool",
    # Quality
    "BlurDetectionTool",
    "BrightnessCheckTool",
    "FaceDetectionTool",
    "ImageResolutionTool",
    "OcclusionCheckTool",
    "PoseEstimationTool",
    "RunAllQualityChecksTool",
    # Ops
    "CICDPipelineTool",
    "DatabaseMigrationTool",
    "DockerComposeTool",
    "EdgeDeploymentTool",
    "EdgeNodeMetricsTool",
    "EnvironmentConfigTool",
    "HealthCheckTool",
    "PrometheusQueryTool",
    "TroubleshootingTool",
]
