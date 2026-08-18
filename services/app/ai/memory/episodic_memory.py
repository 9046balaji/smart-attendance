"""
Episodic Memory & ReAct Reflection Engine.

Logs past workflow execution traces and intermediate tool observations per session/student.
When a tool call fails or returns low-confidence results, the Reflection Engine analyzes prior error logs
and recommends corrective parameter adjustments or alternative tools.
"""

import time
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


@dataclass
class EpisodeTrace:
    session_id: str
    step_num: int
    thought: str
    tool_name: str
    tool_input: Dict[str, Any]
    tool_output: Any
    is_error: bool = False
    error_message: Optional[str] = None
    reflection: Optional[str] = None
    timestamp: float = field(default_factory=time.time)


class EpisodicMemoryStore:
    """
    In-memory and persistent store for episodic execution traces and reflection logs.
    """

    def __init__(self, max_episodes_per_session: int = 50):
        self.max_episodes = max_episodes_per_session
        self._store: Dict[str, List[EpisodeTrace]] = {}

    def log_episode(
        self,
        session_id: str,
        step_num: int,
        thought: str,
        tool_name: str,
        tool_input: Dict[str, Any],
        tool_output: Any,
        is_error: bool = False,
        error_message: Optional[str] = None,
    ) -> EpisodeTrace:
        """
        Record a single execution episode in memory.
        """
        if session_id not in self._store:
            self._store[session_id] = []

        reflection = None
        if is_error:
            reflection = self.reflect_on_error(tool_name, error_message or "Unknown tool error")

        trace = EpisodeTrace(
            session_id=session_id,
            step_num=step_num,
            thought=thought,
            tool_name=tool_name,
            tool_input=tool_input,
            tool_output=tool_output,
            is_error=is_error,
            error_message=error_message,
            reflection=reflection,
        )
        
        self._store[session_id].append(trace)
        if len(self._store[session_id]) > self.max_episodes:
            self._store[session_id].pop(0)

        logger.info("Episodic trace logged for session %s (Step %d, Tool: %s, Error: %s)", session_id, step_num, tool_name, is_error)
        return trace

    def reflect_on_error(self, tool_name: str, error_message: str) -> str:
        """
        Generate reflection diagnosis and corrective recommendation for failed tool calls.
        """
        err_lower = error_message.lower()
        if "not found" in err_lower or "404" in err_lower:
            return f"Reflection for '{tool_name}': Resource was not found. Try expanding query scope or verifying ID format."
        elif "timeout" in err_lower or "connection" in err_lower:
            return f"Reflection for '{tool_name}': Network/IO timeout. Retry tool invocation after 1.0s backoff."
        elif "permission" in err_lower or "unauthorized" in err_lower:
            return f"Reflection for '{tool_name}': Authorization failure. Escalating to human operator or check RBAC roles."
        else:
            return f"Reflection for '{tool_name}': Tool failed with '{error_message}'. Check input payload structure."

    def get_session_history(self, session_id: str) -> List[EpisodeTrace]:
        """Retrieve execution traces for a session."""
        return self._store.get(session_id, [])

    def get_recent_reflections(self, session_id: str) -> List[str]:
        """Get list of reflection notes generated in current session."""
        traces = self.get_session_history(session_id)
        return [t.reflection for t in traces if t.reflection]
