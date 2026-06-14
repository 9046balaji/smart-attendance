"""
Log Aggregation & Analysis

Reads audit logs and student metrics, provides analysis and trending.
Supports querying by student, date range, enrollment status, etc.
"""

import json
import logging
import os
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from pathlib import Path


logger = logging.getLogger(__name__)


class AuditLogReader:
    """Reads and analyzes DPDP-compliant audit logs."""
    
    def __init__(self, audit_log_path: str):
        """Initialize reader for an audit log file.
        
        Args:
            audit_log_path: Path to the .jsonl audit log file.
        """
        self.log_path = audit_log_path
        self._events = []
        self._load_events()
    
    def _load_events(self) -> None:
        """Load all events from the audit log."""
        if not os.path.exists(self.log_path):
            logger.warning("Audit log not found: %s", self.log_path)
            return
        
        try:
            with open(self.log_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                        self._events.append(event)
                    except json.JSONDecodeError as e:
                        logger.warning("Failed to parse audit log line: %s", e)
        except IOError as e:
            logger.error("Failed to read audit log: %s", e)
    
    def get_all_events(self) -> List[Dict]:
        """Return all events."""
        return self._events.copy()
    
    def get_events_by_type(self, event_type: str) -> List[Dict]:
        """Filter events by type.
        
        Args:
            event_type: Event type (e.g., 'enrollment_complete', 'batch_summary')
        
        Returns:
            List of matching events.
        """
        return [e for e in self._events if e.get("event") == event_type]
    
    def get_enrollment_events(self) -> List[Dict]:
        """Return all enrollment events (start, complete, failed)."""
        types = ["enrollment_start", "enrollment_complete", "enrollment_failed"]
        return [e for e in self._events if e.get("event") in types]
    
    def get_batch_summary(self) -> Optional[Dict]:
        """Return the batch summary event, if any."""
        events = self.get_events_by_type("batch_summary")
        return events[-1] if events else None
    
    def count_events_by_type(self) -> Dict[str, int]:
        """Return a count of events by type."""
        counts = {}
        for event in self._events:
            event_type = event.get("event", "unknown")
            counts[event_type] = counts.get(event_type, 0) + 1
        return counts
    
    def get_events_in_date_range(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict]:
        """Filter events by timestamp range.
        
        Args:
            start_date: Start of range (UTC)
            end_date: End of range (UTC)
        
        Returns:
            List of events within the range.
        """
        result = []
        for event in self._events:
            ts_str = event.get("timestamp", "")
            try:
                ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                if start_date <= ts <= end_date:
                    result.append(event)
            except (ValueError, AttributeError):
                pass
        return result


class MetricsAggregator:
    """Aggregates metrics from multiple batch reports."""
    
    def __init__(self):
        self.batch_reports: List[Dict] = []
    
    def add_batch_report(self, report: Dict) -> None:
        """Add a batch metrics report."""
        self.batch_reports.append(report)
    
    def load_batch_reports_from_dir(self, reports_dir: str) -> None:
        """Load all JSON report files from a directory.
        
        Args:
            reports_dir: Directory containing JSON batch reports.
        """
        if not os.path.isdir(reports_dir):
            logger.warning("Reports directory not found: %s", reports_dir)
            return
        
        for filename in os.listdir(reports_dir):
            if filename.endswith(".json"):
                filepath = os.path.join(reports_dir, filename)
                try:
                    with open(filepath, "r", encoding="utf-8") as f:
                        report = json.load(f)
                        self.add_batch_report(report)
                except (IOError, json.JSONDecodeError) as e:
                    logger.warning("Failed to load report %s: %s", filename, e)
    
    def compute_statistics(self) -> Dict:
        """Compute aggregate statistics across all batches.
        
        Returns:
            Dict with summary statistics.
        """
        if not self.batch_reports:
            return {}
        
        # Extract metrics from all batches
        enrollment_rates = [
            r.get("enrollment", {}).get("success_rate", 0)
            for r in self.batch_reports
        ]
        variant_rates = [
            r.get("variants", {}).get("acceptance_rate", 0)
            for r in self.batch_reports
        ]
        durations = [
            r.get("total_duration_seconds", 0)
            for r in self.batch_reports
        ]
        total_students = sum(
            r.get("enrollment", {}).get("total_students", 0)
            for r in self.batch_reports
        )
        successful_enrollments = sum(
            r.get("enrollment", {}).get("successfully_enrolled", 0)
            for r in self.batch_reports
        )
        
        def mean(values):
            return sum(values) / len(values) if values else 0.0
        
        def percentile(values, p):
            if not values:
                return 0.0
            sorted_vals = sorted(values)
            idx = int((p / 100.0) * len(sorted_vals))
            return sorted_vals[min(idx, len(sorted_vals) - 1)]
        
        return {
            "num_batches": len(self.batch_reports),
            "total_students": total_students,
            "total_successful_enrollments": successful_enrollments,
            "enrollment_success_rate": successful_enrollments / total_students if total_students > 0 else 0.0,
            "enrollment_rate_stats": {
                "min": min(enrollment_rates) if enrollment_rates else 0.0,
                "max": max(enrollment_rates) if enrollment_rates else 0.0,
                "mean": mean(enrollment_rates),
                "p50": percentile(enrollment_rates, 50),
                "p95": percentile(enrollment_rates, 95),
            },
            "variant_acceptance_rate_stats": {
                "min": min(variant_rates) if variant_rates else 0.0,
                "max": max(variant_rates) if variant_rates else 0.0,
                "mean": mean(variant_rates),
                "p50": percentile(variant_rates, 50),
                "p95": percentile(variant_rates, 95),
            },
            "duration_stats": {
                "total_seconds": sum(durations),
                "min_seconds": min(durations) if durations else 0.0,
                "max_seconds": max(durations) if durations else 0.0,
                "mean_seconds": mean(durations),
            },
        }
    
    def get_tier_performance_comparison(self) -> Dict[str, Dict]:
        """Compare tier performance across all batches.
        
        Returns:
            Dict keyed by tier name with aggregated metrics.
        """
        tier_data: Dict[str, List[Dict]] = {}
        
        for report in self.batch_reports:
            tiers = report.get("tiers", {})
            for tier_name, tier_metrics in tiers.items():
                if tier_name not in tier_data:
                    tier_data[tier_name] = []
                tier_data[tier_name].append(tier_metrics)
        
        result = {}
        for tier_name, metrics_list in tier_data.items():
            if not metrics_list:
                continue
            
            success_rates = [m.get("success_rate", 0.0) for m in metrics_list]
            mean_times = [m.get("mean_time", 0.0) for m in metrics_list]
            
            def mean(values):
                return sum(values) / len(values) if values else 0.0
            
            result[tier_name] = {
                "samples": len(metrics_list),
                "mean_success_rate": mean(success_rates),
                "min_success_rate": min(success_rates) if success_rates else 0.0,
                "max_success_rate": max(success_rates) if success_rates else 0.0,
                "mean_latency_seconds": mean(mean_times),
                "min_latency_seconds": min(mean_times) if mean_times else 0.0,
                "max_latency_seconds": max(mean_times) if mean_times else 0.0,
            }
        
        return result
    
    def export_summary_report(self, output_path: str) -> str:
        """Generate and export an aggregated summary report as JSON.
        
        Args:
            output_path: Where to write the JSON report.
        
        Returns:
            Absolute path to the written report.
        """
        summary = {
            "generated_at": datetime.now().isoformat(),
            "statistics": self.compute_statistics(),
            "tier_performance": self.get_tier_performance_comparison(),
        }
        
        try:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)
            logger.info("Summary report written: %s", output_path)
            return os.path.abspath(output_path)
        except IOError as e:
            logger.error("Failed to write summary report: %s", e)
            raise
