"""
Enterprise Agent Telemetry & Step Tracer — Microsecond-level step tracing and telemetry collector.

Tracks the complete agent execution lifecycle:
User Input -> Thought -> Tool Call -> Tool Result -> Final Output.
Measures Time-to-First-Token (TTFT), token consumption, latency, and enforces runaway loop limits.
"""

import time
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


@dataclass
class TraceStep:
    step_number: int
    step_type: str  # "THOUGHT", "TOOL_CALL", "TOOL_OUTPUT", "FINAL_ANSWER"
    name: Optional[str] = None
    input_payload: Optional[Any] = None
    output_payload: Optional[Any] = None
    latency_ms: float = 0.0
    tokens_used: int = 0
    error: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AgentExecutionTracer:
    """
    Stateful execution tracer for a single agent session.
    Calculates TTFT, latency, token budgets, and step-by-step audit logs.
    """

    def __init__(self, session_id: str, agent_name: str, max_steps: int = 15, max_token_budget: int = 50000):
        self.session_id = session_id
        self.agent_name = agent_name
        self.max_steps = max_steps
        self.max_token_budget = max_token_budget
        
        self.start_time: float = time.perf_counter()
        self.first_token_time: Optional[float] = None
        self.steps: List[TraceStep] = []
        self.total_tokens: int = 0
        self.status: str = "IN_PROGRESS"
        self._current_step_num: int = 0

    def record_first_token(self) -> float:
        """Mark Time to First Token (TTFT)."""
        if self.first_token_time is None:
            self.first_token_time = time.perf_counter()
            ttft_ms = (self.first_token_time - self.start_time) * 1000.0
            logger.info("Session %s [%s] TTFT: %.2f ms", self.session_id, self.agent_name, ttft_ms)
            return ttft_ms
        return (self.first_token_time - self.start_time) * 1000.0

    def start_step(self, step_type: str, name: Optional[str] = None, input_payload: Optional[Any] = None) -> TraceStep:
        """Start a new trace step."""
        self._current_step_num += 1
        if self._current_step_num > self.max_steps:
            self.status = "RUNAWAY_LOOP_EXCEEDED"
            raise RuntimeError(f"Agent exceeded maximum allowed step budget ({self.max_steps} steps)")

        step = TraceStep(
            step_number=self._current_step_num,
            step_type=step_type,
            name=name,
            input_payload=input_payload,
        )
        self.steps.append(step)
        return step

    def complete_step(self, step: TraceStep, output_payload: Optional[Any] = None, tokens: int = 0, error: Optional[str] = None) -> None:
        """Complete an in-flight trace step."""
        step.output_payload = output_payload
        step.tokens_used = tokens
        step.error = error
        
        self.total_tokens += tokens
        if self.total_tokens > self.max_token_budget:
            self.status = "TOKEN_BUDGET_EXCEEDED"
            raise RuntimeError(f"Agent exceeded token budget ({self.total_tokens}/{self.max_token_budget})")

    def get_summary(self) -> Dict[str, Any]:
        """Generate full execution trace telemetry summary."""
        total_duration_ms = (time.perf_counter() - self.start_time) * 1000.0
        ttft_ms = ((self.first_token_time - self.start_time) * 1000.0) if self.first_token_time else None

        return {
            "session_id": self.session_id,
            "agent_name": self.agent_name,
            "status": self.status,
            "total_duration_ms": round(total_duration_ms, 2),
            "ttft_ms": round(ttft_ms, 2) if ttft_ms else None,
            "total_steps": len(self.steps),
            "total_tokens": self.total_tokens,
            "steps": [
                {
                    "step_number": s.step_number,
                    "step_type": s.step_type,
                    "name": s.name,
                    "latency_ms": round(s.latency_ms, 2),
                    "tokens": s.tokens_used,
                    "error": s.error,
                    "timestamp": s.timestamp,
                }
                for s in self.steps
            ],
        }
