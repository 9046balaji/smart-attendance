"""
Agent Tool Registry — lightweight RBAC + capability metadata for all agent tools.

A plain dict: no decorators, no plugin discovery, no reflection.
Each entry maps a logical tool name to its permission requirements and
infrastructure requirements.

Usage:
    from app.ai.tool_registry import TOOL_REGISTRY, check_tool_permission

    # In an endpoint or middleware:
    check_tool_permission("faiss_erase", user_role)  # raises HTTPException if denied
"""

from fastapi import HTTPException

# ── Registry ──────────────────────────────────────────────────────────────────
# Keys: logical tool/operation name
# Values:
#   permissions  — list of roles allowed to invoke this tool
#   gpu_required — True if this operation needs a CUDA GPU (runs on Windows host)
#   enabled_env  — optional env var that must be "true" to enable this tool (feature flag)
#   description  — human-readable summary

TOOL_REGISTRY: dict[str, dict] = {
    # Photo Quality Agent
    "validate_photo": {
        "permissions": ["student", "admin", "superadmin"],
        "gpu_required": False,
        "description": "Assess student photo quality (blur, face, pose, lighting, resolution)",
    },
    # Enrollment Agent
    "enroll_batch": {
        "permissions": ["admin", "superadmin"],
        "gpu_required": True,
        "description": "Bulk enroll a section of students from CSV through the full pipeline",
    },
    "retry_enrollment": {
        "permissions": ["admin", "superadmin"],
        "gpu_required": True,
        "description": "Retry failed enrollment jobs for a given section",
    },
    "enrollment_status": {
        "permissions": ["admin", "superadmin"],
        "gpu_required": False,
        "description": "Query the enrollment statistics for a section",
    },
    # FAISS Lifecycle Agent
    "faiss_status": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "Get FAISS index metadata and stats",
    },
    "faiss_validate": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "Run structural validation on the FAISS index",
    },
    "faiss_erase": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "DPDP Right-to-Erasure: permanently delete student embeddings",
    },
    "faiss_backup": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "Backup encrypted FAISS index to a target path",
    },
    "faiss_restore": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "Restore FAISS index from an encrypted backup",
    },
    "faiss_rebuild": {
        "permissions": ["superadmin"],
        "gpu_required": True,
        "description": "Rebuild the FAISS index from stored embeddings",
    },
    "faiss_compact": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "Remove erased vectors from the index to reclaim space",
    },
    # Diagnostics Agent
    "diagnose_health": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "Run a full health check across all system components",
    },
    "diagnose_gpu": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "Query GPU/CUDA status via nvidia-smi",
    },
    "diagnose_troubleshoot": {
        "permissions": ["superadmin"],
        "gpu_required": False,
        "description": "Start an async LLM-powered root cause analysis session",
    },
    # Optional / Experimental (controlled by feature flags)
    "codeformer_restore": {
        "permissions": ["admin", "superadmin"],
        "gpu_required": True,
        "enabled_env": "ENABLE_CODEFORMER",
        "description": "CodeFormer face restoration — GPU host only, experimental",
    },
    "instantid_augment": {
        "permissions": ["admin", "superadmin"],
        "gpu_required": True,
        "enabled_env": "ENABLE_INSTANTID",
        "description": "InstantID augmentation — GPU host only, experimental",
    },
}

# ── Role ordering (higher index = more privileged) ────────────────────────────
_ROLE_ORDER = ["student", "faculty", "admin", "superadmin"]


def check_tool_permission(tool_name: str, user_role: str) -> None:
    """
    Check that user_role is permitted to invoke the named tool.
    Also checks feature flags for experimental tools.
    Raises HTTP 403 if denied, HTTP 404 if tool is unknown.
    """
    import os

    entry = TOOL_REGISTRY.get(tool_name)
    if entry is None:
        raise HTTPException(404, f"Unknown tool: '{tool_name}'")

    # Feature flag check
    env_key = entry.get("enabled_env")
    if env_key and os.environ.get(env_key, "false").lower() != "true":
        raise HTTPException(
            403,
            f"Tool '{tool_name}' is disabled. "
            f"Set environment variable {env_key}=true to enable it.",
        )

    # RBAC check
    if user_role not in entry["permissions"]:
        raise HTTPException(
            403,
            f"Role '{user_role}' is not permitted to use tool '{tool_name}'. "
            f"Required: one of {entry['permissions']}",
        )


def list_tools_for_role(user_role: str) -> list[dict]:
    """Return all tools accessible to a given role (for UI display)."""
    import os

    accessible = []
    for name, meta in TOOL_REGISTRY.items():
        if user_role not in meta["permissions"]:
            continue
        env_key = meta.get("enabled_env")
        enabled = not env_key or os.environ.get(env_key, "false").lower() == "true"
        accessible.append({
            "tool": name,
            "description": meta["description"],
            "gpu_required": meta["gpu_required"],
            "enabled": enabled,
        })
    return accessible
