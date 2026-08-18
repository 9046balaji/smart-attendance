"""
Runtime Tool RBAC Guard & Tool Risk Rating Control System.

Categorizes tools by Risk Level (LOW_READ, MEDIUM_NOTIFY, HIGH_MUTATE) and validates user permissions.
High-risk database mutations require admin/superadmin authorization or explicit HITL confirmation tokens.
"""

import logging
from enum import Enum
from typing import Dict, Set, Optional, Any

logger = logging.getLogger(__name__)


class ToolRiskLevel(str, Enum):
    LOW_READ = "LOW_READ"            # Read-only queries, context retrievals
    MEDIUM_NOTIFY = "MEDIUM_NOTIFY"  # Notifications, calendar checks, OCR scanning
    HIGH_MUTATE = "HIGH_MUTATE"      # DB writes, attendance overrides, data erasures


TOOL_RISK_RATINGS: Dict[str, ToolRiskLevel] = {
    # Low Risk (Read-Only)
    "fetch_attendance_db": ToolRiskLevel.LOW_READ,
    "student_attendance_context": ToolRiskLevel.LOW_READ,
    "get_enrolled_ref_crops": ToolRiskLevel.LOW_READ,
    "validate_photo": ToolRiskLevel.LOW_READ,
    "get_enrollment_status": ToolRiskLevel.LOW_READ,
    "pdf_document_ocr": ToolRiskLevel.LOW_READ,
    "academic_calendar_check": ToolRiskLevel.LOW_READ,
    "rtsp_frame_buffer_retriever": ToolRiskLevel.LOW_READ,
    "pii_guardrail_sanitizer": ToolRiskLevel.LOW_READ,
    
    # Medium Risk (Notifications & Processing)
    "notification_dispatcher": ToolRiskLevel.MEDIUM_NOTIFY,
    "or_tools_substitute_solver": ToolRiskLevel.MEDIUM_NOTIFY,
    "shap_attribution_visualizer": ToolRiskLevel.MEDIUM_NOTIFY,
    "batch_enroll_students": ToolRiskLevel.MEDIUM_NOTIFY,
    
    # High Risk (Mutations & Erasures)
    "auto_commit_attendance": ToolRiskLevel.HIGH_MUTATE,
    "override_attendance_db": ToolRiskLevel.HIGH_MUTATE,
    "auto_approve_db": ToolRiskLevel.HIGH_MUTATE,
    "assign_substitute_db": ToolRiskLevel.HIGH_MUTATE,
    "postgres_student_purger": ToolRiskLevel.HIGH_MUTATE,
    "faiss_vector_purger": ToolRiskLevel.HIGH_MUTATE,
    "redis_cache_purger": ToolRiskLevel.HIGH_MUTATE,
    "database_migration": ToolRiskLevel.HIGH_MUTATE,
    "erase_student": ToolRiskLevel.HIGH_MUTATE,
}


class ToolRBACGuard:
    """
    Validates user role permissions and tool risk ratings before tool execution.
    """

    ROLE_PERMISSIONS: Dict[str, Set[str]] = {
        "superadmin": {"*"},
        "admin": {
            "validate_photo", "import_csv", "batch_enroll_students", "process_single_student",
            "get_enrollment_status", "validate_csv_format", "verify_enrollment",
            "health_check", "docker_compose", "troubleshoot", "edge_node_metrics",
            "prometheus_query", "database_migration", "environment_config", "cicd_pipeline",
            "pdf_document_ocr", "academic_calendar_check", "or_tools_substitute_solver",
            "notification_dispatcher", "rtsp_frame_buffer_retriever", "shap_attribution_visualizer",
            "postgres_student_purger", "faiss_vector_purger", "redis_cache_purger",
            "pii_guardrail_sanitizer", "student_attendance_context", "get_index_info",
            "validate_index", "erase_student", "erasure_status", "rebuild_index",
            "auto_commit_attendance", "override_attendance_db", "auto_approve_db", "assign_substitute_db"
        },
        "faculty": {
            "validate_photo", "get_enrollment_status", "verify_enrollment", "health_check",
            "pdf_document_ocr", "academic_calendar_check", "or_tools_substitute_solver",
            "notification_dispatcher", "rtsp_frame_buffer_retriever", "shap_attribution_visualizer",
            "student_attendance_context", "pii_guardrail_sanitizer", "auto_approve_db"
        },
        "student": {
            "validate_photo", "student_attendance_context", "pii_guardrail_sanitizer", "pdf_document_ocr"
        },
    }

    def get_tool_risk(self, tool_name: str) -> ToolRiskLevel:
        """Return declared risk level for a tool."""
        return TOOL_RISK_RATINGS.get(tool_name, ToolRiskLevel.MEDIUM_NOTIFY)

    def check_permission(
        self,
        tool_name: str,
        user_role: str,
        user_id: Optional[Any] = None,
        approval_token_provided: bool = False
    ) -> bool:
        """
        Verify if user_role has permission to execute tool_name.
        Enforces extra approval token for HIGH_MUTATE tools if called by non-admin roles.
        """
        risk = self.get_tool_risk(tool_name)
        
        # High Risk Mutation Protection
        if risk == ToolRiskLevel.HIGH_MUTATE and user_role not in ("superadmin", "admin") and not approval_token_provided:
            logger.warning("HIGH_MUTATE Tool execution blocked! Tool '%s' requires admin role or approval token.", tool_name)
            raise PermissionError(f"High-risk tool '{tool_name}' requires admin authorization or HITL approval token.")

        role_allowed = self.ROLE_PERMISSIONS.get(user_role, set())
        if "*" in role_allowed or tool_name in role_allowed:
            return True

        logger.warning("RBAC Guard Blocked: User %s (Role: %s) attempted to execute tool '%s'", user_id, user_role, tool_name)
        raise PermissionError(f"Role '{user_role}' is not authorized to execute tool '{tool_name}'")
