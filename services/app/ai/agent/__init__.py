"""
app.ai.agent — Agent orchestration package.

Exposes executor factories, background workers, state management,
memory trace callbacks, startup recovery, and the background reaper
scheduler.
"""

from .executor import (
    _create_enrollment_agent,
    _create_diagnostics_agent,
    _create_quality_agent,
    _run_agent_with_timeout,
    _run_generic_task,
    run_enrollment_task,
    run_diagnostics_task,
    run_faiss_task,
)
from .memory import create_agent_step_callback, dispose_sync_engine
from .state import (
    create_job,
    mark_running,
    mark_completed,
    mark_failed,
    mark_cancelled,
    reap_timed_out_jobs,
    get_job,
    list_jobs_for_user,
)
from .recovery import recover_orphaned_jobs
from .scheduler import start_reaper_loop

__all__ = [
    "_create_enrollment_agent",
    "_create_diagnostics_agent",
    "_create_quality_agent",
    "_run_agent_with_timeout",
    "_run_generic_task",
    "run_enrollment_task",
    "run_diagnostics_task",
    "run_faiss_task",
    "create_agent_step_callback",
    "dispose_sync_engine",
    "create_job",
    "mark_running",
    "mark_completed",
    "mark_failed",
    "mark_cancelled",
    "reap_timed_out_jobs",
    "get_job",
    "list_jobs_for_user",
    "recover_orphaned_jobs",
    "start_reaper_loop",
]
