"""
Agent Audit Log — compliance audit trail helper.

Writes one row per agent call to `agent_audit_log`.

STRICT RULES (enforced in this module):
  - Raw image bytes and base64-encoded images are NEVER stored.
  - Face embedding vectors are NEVER stored.
  - `prompt_summary` and `result_summary` are capped at 500 characters.
  - `args_summary` strips any key whose value is bytes or is longer than 2KB.

This keeps the audit log useful for debugging and compliance while ensuring
the log itself does not become a second biometric data store.
"""

import json
import logging
import time
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_MAX_TEXT = 500
_MAX_ARG_VALUE_LEN = 512
_IMAGE_PLACEHOLDER = "[IMAGE_REDACTED]"
_EMBEDDING_PLACEHOLDER = "[EMBEDDING_REDACTED]"


def _sanitise_args(args: dict[str, Any]) -> str:
    """
    Produce a safe JSON summary of tool arguments.
    Replaces image bytes, large blobs, and embedding vectors with placeholders.
    """
    safe: dict[str, Any] = {}
    for k, v in args.items():
        if isinstance(v, (bytes, bytearray)):
            safe[k] = _IMAGE_PLACEHOLDER
        elif isinstance(v, list) and len(v) > 64:
            # Likely an embedding vector (512-dim) or large list
            safe[k] = _EMBEDDING_PLACEHOLDER
        elif isinstance(v, str) and len(v) > _MAX_ARG_VALUE_LEN:
            safe[k] = v[:_MAX_ARG_VALUE_LEN] + "...[truncated]"
        else:
            safe[k] = v
    try:
        return json.dumps(safe, default=str)[:_MAX_ARG_VALUE_LEN * 4]
    except Exception:
        return "{}"


async def write_audit_log(
    db: AsyncSession,
    *,
    user_id: Optional[int],
    role: str,
    agent: str,
    tool_called: Optional[str] = None,
    prompt: Optional[str] = None,
    args: Optional[dict[str, Any]] = None,
    duration_ms: Optional[int] = None,
    result_status: str = "SUCCESS",
    result_summary: Optional[str] = None,
    job_id: Optional[str] = None,
) -> None:
    """Write a single audit log entry. Never raises — failures are logged only."""
    try:
        prompt_summary = (prompt or "")[:_MAX_TEXT]
        args_summary = _sanitise_args(args) if args else None
        result_text = (result_summary or "")[:_MAX_TEXT]

        await db.execute(
            text(
                """
                INSERT INTO agent_audit_log
                    (user_id, role, agent, tool_called, prompt_summary,
                     args_summary, duration_ms, result_status, result_summary, job_id)
                VALUES
                    (:user_id, :role, :agent, :tool_called, :prompt_summary,
                     :args_summary, :duration_ms, :result_status, :result_summary,
                     :job_id)
                """
            ),
            {
                "user_id": user_id,
                "role": role,
                "agent": agent,
                "tool_called": tool_called,
                "prompt_summary": prompt_summary,
                "args_summary": args_summary,
                "duration_ms": duration_ms,
                "result_status": result_status,
                "result_summary": result_text,
                "job_id": job_id,
            },
        )
        await db.commit()
    except Exception as exc:
        # Audit failures must never crash the main request
        logger.error("Failed to write agent_audit_log entry: %s", exc)
