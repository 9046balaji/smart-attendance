"""
SmartClass EAP — Pipeline Profiler & Latency Telemetry

Provides high-resolution microsecond/millisecond stage timers, model inference
profiling, and throughput metrics collection for the Enrollment Augmentation Pipeline.
"""

import time
import json
import logging
from collections import defaultdict
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)


class StageTimer:
    """Context manager for measuring stage execution time."""

    def __init__(self, profiler: "PipelineProfiler", stage_name: str) -> None:
        self.profiler = profiler
        self.stage_name = stage_name
        self.start_time: float = 0.0

    def __enter__(self) -> "StageTimer":
        self.start_time = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        elapsed_ms = (time.perf_counter() - self.start_time) * 1000.0
        self.profiler.record_stage(self.stage_name, elapsed_ms)


class PipelineProfiler:
    """Collects, aggregates, and reports pipeline performance metrics."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._stage_latencies: Dict[str, List[float]] = defaultdict(list)
        self._model_latencies: Dict[str, List[float]] = defaultdict(list)
        self._student_count: int = 0
        self._batch_start_time: Optional[float] = None
        self._batch_duration: float = 0.0

    def start_batch(self) -> None:
        """Mark start of batch execution."""
        if self.enabled:
            self._batch_start_time = time.perf_counter()

    def end_batch(self, total_students: int) -> None:
        """Mark completion of batch execution."""
        if self.enabled and self._batch_start_time is not None:
            self._batch_duration = time.perf_counter() - self._batch_start_time
            self._student_count = total_students

    def time_stage(self, stage_name: str) -> StageTimer:
        """Return context manager for timing a stage."""
        return StageTimer(self, stage_name)

    def record_stage(self, stage_name: str, duration_ms: float) -> None:
        """Record stage latency in milliseconds."""
        if self.enabled:
            self._stage_latencies[stage_name].append(duration_ms)

    def record_model(self, model_name: str, duration_ms: float) -> None:
        """Record model inference latency in milliseconds."""
        if self.enabled:
            self._model_latencies[model_name].append(duration_ms)

    def get_stage_stats(self) -> Dict[str, Dict[str, float]]:
        """Compute min, max, mean, and p95 latency statistics per stage."""
        stats = {}
        for stage, latencies in self._stage_latencies.items():
            if not latencies:
                continue
            sorted_lat = sorted(latencies)
            n = len(sorted_lat)
            p95_idx = max(0, int(n * 0.95) - 1)
            stats[stage] = {
                "count": n,
                "total_ms": round(sum(latencies), 2),
                "mean_ms": round(sum(latencies) / n, 2),
                "min_ms": round(sorted_lat[0], 2),
                "max_ms": round(sorted_lat[-1], 2),
                "p95_ms": round(sorted_lat[p95_idx], 2),
            }
        return stats

    def get_model_stats(self) -> Dict[str, Dict[str, float]]:
        """Compute statistics for individual ML models."""
        stats = {}
        for model, latencies in self._model_latencies.items():
            if not latencies:
                continue
            sorted_lat = sorted(latencies)
            n = len(sorted_lat)
            p95_idx = max(0, int(n * 0.95) - 1)
            stats[model] = {
                "count": n,
                "total_ms": round(sum(latencies), 2),
                "mean_ms": round(sum(latencies) / n, 2),
                "min_ms": round(sorted_lat[0], 2),
                "max_ms": round(sorted_lat[-1], 2),
                "p95_ms": round(sorted_lat[p95_idx], 2),
            }
        return stats

    def get_summary_report(self) -> Dict[str, Any]:
        """Build structured summary telemetry dictionary."""
        stage_stats = self.get_stage_stats()
        model_stats = self.get_model_stats()
        throughput = (
            round(self._student_count / self._batch_duration, 2)
            if self._batch_duration > 0
            else 0.0
        )
        return {
            "total_students": self._student_count,
            "batch_duration_sec": round(self._batch_duration, 2),
            "throughput_students_per_sec": throughput,
            "stages": stage_stats,
            "models": model_stats,
        }

    def format_markdown_table(self) -> str:
        """Format profiling results into GitHub-flavored Markdown tables."""
        summary = self.get_summary_report()
        lines = [
            "### Pipeline Latency & Telemetry Profile",
            f"- **Total Students Processed:** {summary['total_students']}",
            f"- **Batch Execution Duration:** {summary['batch_duration_sec']} s",
            f"- **System Throughput:** {summary['throughput_students_per_sec']} students/sec",
            "",
            "#### Pipeline Stage Latency (ms)",
            "| Stage Name | Calls | Mean (ms) | Min (ms) | Max (ms) | P95 (ms) | Total (ms) |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]

        for stage, data in summary["stages"].items():
            lines.append(
                f"| `{stage}` | {data['count']} | {data['mean_ms']} | {data['min_ms']} | {data['max_ms']} | {data['p95_ms']} | {data['total_ms']} |"
            )

        if summary["models"]:
            lines.extend([
                "",
                "#### Model Inference Latency (ms)",
                "| Model Name | Invocations | Mean (ms) | Min (ms) | Max (ms) | P95 (ms) | Total (ms) |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ])
            for model, data in summary["models"].items():
                lines.append(
                    f"| `{model}` | {data['count']} | {data['mean_ms']} | {data['min_ms']} | {data['max_ms']} | {data['p95_ms']} | {data['total_ms']} |"
                )

        return "\n".join(lines)

    def export_json(self, output_path: str) -> None:
        """Export telemetry report to JSON file."""
        report = self.get_summary_report()
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        logger.info("Exported profiling telemetry report to %s", output_path)
