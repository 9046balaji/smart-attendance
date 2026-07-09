"""
app.ai.agent — Agent orchestration package.

Exposes executor factories, background workers, state management,
memory trace callbacks, startup recovery, and the background reaper
scheduler.
"""

from .executor import (
    _create_diagnostics_agent,
    _create_enrollment_agent,
    _create_quality_agent,
    _run_agent_with_timeout,
    _run_generic_task,
    run_diagnostics_task,
    run_enrollment_task,
    run_faiss_task,
)
from .memory import create_agent_step_callback, dispose_sync_engine
from .recovery import recover_orphaned_jobs
from .scheduler import start_reaper_loop
from .state import (
    create_job,
    get_job,
    list_jobs_for_user,
    mark_cancelled,
    mark_completed,
    mark_failed,
    mark_running,
    reap_timed_out_jobs,
)

__all__ = [
    "_create_diagnostics_agent",
    "_create_enrollment_agent",
    "_create_quality_agent",
    "_run_agent_with_timeout",
    "_run_generic_task",
    "create_agent_step_callback",
    "create_job",
    "dispose_sync_engine",
    "get_job",
    "list_jobs_for_user",
    "mark_cancelled",
    "mark_completed",
    "mark_failed",
    "mark_running",
    "reap_timed_out_jobs",
    "recover_orphaned_jobs",
    "run_diagnostics_task",
    "run_enrollment_task",
    "run_faiss_task",
    "start_reaper_loop",
]
