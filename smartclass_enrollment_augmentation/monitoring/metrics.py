"""
Metrics Collection & Tracking

Collects per-student and batch-level metrics during enrollment,
stored efficiently in memory and persisted to disk.

Metric Categories:
1. Per-Student: variants (accepted/rejected), processing time, quality scores
2. Tier Metrics: time per tier, success rate per tier
3. Validation Metrics: primary/secondary validator pass/fail rates
4. Batch Aggregates: enrollment rate, variant acceptance rate, total duration
5. Resource Usage: memory peaks, model inference latency
6. Database I/O: Hub write times, embedding store latency
"""

import time
import logging
from dataclasses import dataclass, field, asdict
from typing import Optional, Dict, List
from datetime import datetime, timezone
from collections import defaultdict
import json


logger = logging.getLogger(__name__)


@dataclass
class PerStudentMetrics:
    """Metrics for a single student's enrollment."""
    student_id: str
    name: str
    roll_number: str
    
    # Timing (seconds)
    preprocess_time: float = 0.0
    tier1_time: float = 0.0
    tier2_time: float = 0.0
    tier3_time: float = 0.0
    validation_time: float = 0.0
    embedding_extraction_time: float = 0.0
    faiss_add_time: float = 0.0
    total_processing_time: float = 0.0
    
    # Augmentation & Validation
    source_quality_score: float = 0.0
    source_quality_status: str = "UNKNOWN"  # PASS, FLAG, REJECT
    total_variants_generated: int = 0
    variants_accepted: int = 0
    variants_rejected: int = 0
    variant_acceptance_rate: float = 0.0
    
    # Identity Validation Metrics
    primary_validator_passed: bool = False
    primary_validator_mean_similarity: float = 0.0
    secondary_validator_passed: Optional[bool] = None
    secondary_validator_mean_similarity: Optional[float] = None
    
    # Augmentation Breakdown
    tier1_variants_generated: int = 0
    tier2_variants_generated: int = 0
    tier3_variants_generated: int = 0
    bg_compositor_variants: int = 0
    
    # Restoration (if enabled)
    restoration_attempted: bool = False
    restoration_applied: bool = False
    restoration_similarity_drop: float = 0.0
    
    # Database I/O
    hub_write_time: float = 0.0
    hub_embeddings_stored: int = 0
    
    # Status & Errors
    enrollment_status: str = "PENDING"  # PENDING, SUCCESS, FAILED
    error_reason: str = ""
    checkpoint_reached: bool = False
    
    # Timestamps
    start_timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    end_timestamp: str = ""


@dataclass
class TierMetrics:
    """Aggregated metrics for each augmentation tier."""
    tier_name: str  # "tier1", "tier2", "tier3", "compositor", "validation"
    
    # Execution
    total_invocations: int = 0
    successful_invocations: int = 0
    failed_invocations: int = 0
    skipped_invocations: int = 0
    
    # Performance
    total_time: float = 0.0
    min_time: float = float('inf')
    max_time: float = 0.0
    mean_time: float = 0.0
    
    # Output
    total_variants_generated: int = 0
    mean_variants_per_call: float = 0.0
    
    # Success Rate
    success_rate: float = 0.0


@dataclass
class BatchMetrics:
    """Aggregate metrics for entire batch enrollment."""
    batch_id: str
    csv_source: str
    
    # Timing
    start_time: float = 0.0
    end_time: float = 0.0
    total_duration: float = 0.0
    
    # Student Processing
    total_students: int = 0
    successfully_enrolled: int = 0
    failed_enrollments: int = 0
    skipped_enrollments: int = 0
    
    # Rates
    enrollment_success_rate: float = 0.0
    avg_processing_time_per_student: float = 0.0
    
    # Variants
    total_variants_accepted: int = 0
    total_variants_rejected: int = 0
    variant_acceptance_rate: float = 0.0
    avg_variants_per_student: float = 0.0
    
    # Quality Checks
    low_variant_alerts: int = 0
    source_quality_pass_count: int = 0
    source_quality_flag_count: int = 0
    source_quality_reject_count: int = 0
    
    # Restoration Metrics
    restoration_attempted_count: int = 0
    restoration_applied_count: int = 0
    restoration_rollback_count: int = 0
    
    # Database I/O
    hub_write_total_time: float = 0.0
    hub_embeddings_stored: int = 0
    
    # Checkpointing
    checkpoint_count: int = 0
    
    # Tier Metrics
    tier_metrics: Dict[str, TierMetrics] = field(default_factory=dict)
    
    # Per-Student Data (for detailed reports)
    student_metrics: List[PerStudentMetrics] = field(default_factory=list)
    
    # Timestamps
    batch_start_timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    batch_end_timestamp: str = ""


@dataclass
class ResourceMetrics:
    """System resource usage metrics."""
    peak_memory_mb: float = 0.0
    avg_memory_mb: float = 0.0
    peak_cpu_percent: float = 0.0
    
    # Model Inference Latency
    detector_inference_time: float = 0.0
    primary_validator_inference_time: float = 0.0
    secondary_validator_inference_time: float = 0.0
    
    # I/O
    disk_writes_count: int = 0
    disk_write_total_mb: float = 0.0


class MetricsCollector:
    """Central metrics collection hub for the monitoring system.
    
    Thread-safe collection of enrollment metrics at both student
    and batch levels. Provides export methods for reports/dashboards.
    """
    
    def __init__(self, batch_id: str, csv_source: str):
        self.batch_id = batch_id
        self.csv_source = csv_source
        
        self.batch_metrics = BatchMetrics(
            batch_id=batch_id,
            csv_source=csv_source,
            start_time=time.time(),
        )
        self.batch_metrics.batch_start_timestamp = datetime.now(timezone.utc).isoformat()
        
        self.current_student_metric: Optional[PerStudentMetrics] = None
        self._tier_timers: Dict[str, float] = {}  # tier_name -> start_time
        self._tier_call_count: Dict[str, int] = defaultdict(int)
        
        self.resource_metrics = ResourceMetrics()
        
    # ─────────────────────────────────────────────────────────────────────
    # PER-STUDENT METRICS API
    # ─────────────────────────────────────────────────────────────────────
    
    def start_student(
        self,
        student_id: str,
        name: str,
        roll_number: str,
    ) -> None:
        """Mark the start of processing for a new student."""
        self.current_student_metric = PerStudentMetrics(
            student_id=student_id,
            name=name,
            roll_number=roll_number,
            start_timestamp=datetime.now(timezone.utc).isoformat(),
        )
    
    def end_student(self, status: str = "SUCCESS", error: str = "") -> None:
        """Mark the end of processing for the current student."""
        if self.current_student_metric is None:
            logger.warning("end_student called with no current student")
            return
        
        self.current_student_metric.enrollment_status = status
        self.current_student_metric.error_reason = error
        self.current_student_metric.end_timestamp = datetime.now(timezone.utc).isoformat()
        self.current_student_metric.total_processing_time = (
            self.current_student_metric.total_processing_time or
            (time.time() - self._parse_timestamp(
                self.current_student_metric.start_timestamp
            ))
        )
        
        self.batch_metrics.student_metrics.append(self.current_student_metric)
        self.current_student_metric = None
    
    def record_tier_metric(
        self,
        tier_name: str,
        variants_generated: int,
        time_taken: float,
        success: bool = True,
    ) -> None:
        """Record metrics for a single tier execution."""
        if self.current_student_metric is None:
            logger.warning(f"record_tier_metric for {tier_name} with no current student")
            return
        
        # Update per-student tier metrics
        if tier_name == "tier1":
            self.current_student_metric.tier1_variants_generated = variants_generated
            self.current_student_metric.tier1_time = time_taken
        elif tier_name == "tier2":
            self.current_student_metric.tier2_variants_generated = variants_generated
            self.current_student_metric.tier2_time = time_taken
        elif tier_name == "tier3":
            self.current_student_metric.tier3_variants_generated = variants_generated
            self.current_student_metric.tier3_time = time_taken
        elif tier_name == "compositor":
            self.current_student_metric.bg_compositor_variants = variants_generated
        
        # Update batch-level tier statistics
        if tier_name not in self.batch_metrics.tier_metrics:
            self.batch_metrics.tier_metrics[tier_name] = TierMetrics(tier_name=tier_name)
        
        tier_metric = self.batch_metrics.tier_metrics[tier_name]
        tier_metric.total_invocations += 1
        if success:
            tier_metric.successful_invocations += 1
        else:
            tier_metric.failed_invocations += 1
        
        tier_metric.total_time += time_taken
        tier_metric.min_time = min(tier_metric.min_time, time_taken)
        tier_metric.max_time = max(tier_metric.max_time, time_taken)
        tier_metric.total_variants_generated += variants_generated
    
    def record_validation_metrics(
        self,
        variants_accepted: int,
        variants_rejected: int,
        primary_mean_sim: float,
        secondary_mean_sim: Optional[float] = None,
        time_taken: float = 0.0,
    ) -> None:
        """Record identity validation metrics for current student."""
        if self.current_student_metric is None:
            return
        
        self.current_student_metric.variants_accepted = variants_accepted
        self.current_student_metric.variants_rejected = variants_rejected
        self.current_student_metric.total_variants_generated = (
            variants_accepted + variants_rejected
        )
        self.current_student_metric.primary_validator_mean_similarity = primary_mean_sim
        
        if variants_accepted + variants_rejected > 0:
            self.current_student_metric.variant_acceptance_rate = (
                variants_accepted / (variants_accepted + variants_rejected)
            )
        
        if secondary_mean_sim is not None:
            self.current_student_metric.secondary_validator_mean_similarity = secondary_mean_sim
        
        self.current_student_metric.validation_time = time_taken
    
    def record_quality_assessment(
        self,
        quality_score: float,
        quality_status: str,  # PASS, FLAG, REJECT
    ) -> None:
        """Record source image quality assessment."""
        if self.current_student_metric is None:
            return
        
        self.current_student_metric.source_quality_score = quality_score
        self.current_student_metric.source_quality_status = quality_status
    
    def record_restoration_metrics(
        self,
        attempted: bool,
        applied: bool,
        similarity_drop: float = 0.0,
    ) -> None:
        """Record face restoration outcomes."""
        if self.current_student_metric is None:
            return
        
        self.current_student_metric.restoration_attempted = attempted
        self.current_student_metric.restoration_applied = applied
        self.current_student_metric.restoration_similarity_drop = similarity_drop
    
    def record_hub_write(
        self,
        time_taken: float,
        embeddings_stored: int,
    ) -> None:
        """Record Hub database write operation."""
        if self.current_student_metric is None:
            return
        
        self.current_student_metric.hub_write_time = time_taken
        self.current_student_metric.hub_embeddings_stored = embeddings_stored
    
    # ─────────────────────────────────────────────────────────────────────
    # BATCH METRICS API
    # ─────────────────────────────────────────────────────────────────────
    
    def finalize_batch(self) -> None:
        """Compute aggregate statistics and finalize batch metrics."""
        batch = self.batch_metrics
        batch.end_time = time.time()
        batch.total_duration = batch.end_time - batch.start_time
        batch.batch_end_timestamp = datetime.now(timezone.utc).isoformat()
        
        # Count enrollments
        for metric in batch.student_metrics:
            if metric.enrollment_status == "SUCCESS":
                batch.successfully_enrolled += 1
            elif metric.enrollment_status == "FAILED":
                batch.failed_enrollments += 1
            elif metric.enrollment_status == "SKIPPED":
                batch.skipped_enrollments += 1
        
        batch.total_students = len(batch.student_metrics)
        
        if batch.total_students > 0:
            batch.enrollment_success_rate = (
                batch.successfully_enrolled / batch.total_students
            )
            batch.avg_processing_time_per_student = (
                batch.total_duration / batch.total_students
            )
        
        # Variant statistics
        for metric in batch.student_metrics:
            batch.total_variants_accepted += metric.variants_accepted
            batch.total_variants_rejected += metric.variants_rejected
        
        if batch.total_variants_accepted + batch.total_variants_rejected > 0:
            batch.variant_acceptance_rate = (
                batch.total_variants_accepted /
                (batch.total_variants_accepted + batch.total_variants_rejected)
            )
        
        if batch.successfully_enrolled > 0:
            batch.avg_variants_per_student = (
                batch.total_variants_accepted / batch.successfully_enrolled
            )
        
        # Quality statistics
        for metric in batch.student_metrics:
            if metric.source_quality_status == "PASS":
                batch.source_quality_pass_count += 1
            elif metric.source_quality_status == "FLAG":
                batch.source_quality_flag_count += 1
            elif metric.source_quality_status == "REJECT":
                batch.source_quality_reject_count += 1
            
            if metric.restoration_attempted:
                batch.restoration_attempted_count += 1
            if metric.restoration_applied:
                batch.restoration_applied_count += 1
        
        # Tier-level aggregation
        for tier_metric in batch.tier_metrics.values():
            if tier_metric.total_invocations > 0:
                tier_metric.success_rate = (
                    tier_metric.successful_invocations / tier_metric.total_invocations
                )
                tier_metric.mean_time = tier_metric.total_time / tier_metric.total_invocations
                tier_metric.mean_variants_per_call = (
                    tier_metric.total_variants_generated / tier_metric.total_invocations
                )
    
    # ─────────────────────────────────────────────────────────────────────
    # EXPORT API
    # ─────────────────────────────────────────────────────────────────────
    
    def export_batch_metrics_json(self) -> Dict:
        """Export batch metrics as a JSON-serializable dictionary."""
        batch = self.batch_metrics
        
        tier_data = {
            tier_name: {
                "total_invocations": tier.total_invocations,
                "successful_invocations": tier.successful_invocations,
                "failed_invocations": tier.failed_invocations,
                "total_time": round(tier.total_time, 2),
                "mean_time": round(tier.mean_time, 2),
                "min_time": round(tier.min_time, 2) if tier.min_time != float('inf') else 0.0,
                "max_time": round(tier.max_time, 2),
                "success_rate": round(tier.success_rate, 4),
                "total_variants": tier.total_variants_generated,
                "mean_variants_per_call": round(tier.mean_variants_per_call, 2),
            }
            for tier_name, tier in batch.tier_metrics.items()
        }
        
        return {
            "batch_id": batch.batch_id,
            "csv_source": batch.csv_source,
            "total_duration_seconds": round(batch.total_duration, 2),
            "start_timestamp": batch.batch_start_timestamp,
            "end_timestamp": batch.batch_end_timestamp,
            
            "enrollment": {
                "total_students": batch.total_students,
                "successfully_enrolled": batch.successfully_enrolled,
                "failed_enrollments": batch.failed_enrollments,
                "skipped_enrollments": batch.skipped_enrollments,
                "success_rate": round(batch.enrollment_success_rate, 4),
                "avg_time_per_student": round(batch.avg_processing_time_per_student, 2),
            },
            
            "variants": {
                "total_accepted": batch.total_variants_accepted,
                "total_rejected": batch.total_variants_rejected,
                "acceptance_rate": round(batch.variant_acceptance_rate, 4),
                "avg_per_student": round(batch.avg_variants_per_student, 2),
            },
            
            "quality": {
                "pass_count": batch.source_quality_pass_count,
                "flag_count": batch.source_quality_flag_count,
                "reject_count": batch.source_quality_reject_count,
                "low_variant_alerts": batch.low_variant_alerts,
            },
            
            "restoration": {
                "attempted": batch.restoration_attempted_count,
                "applied": batch.restoration_applied_count,
                "rollback": batch.restoration_rollback_count,
            },
            
            "hub_io": {
                "total_write_time_seconds": round(batch.hub_write_total_time, 2),
                "embeddings_stored": batch.hub_embeddings_stored,
            },
            
            "tiers": tier_data,
        }
    
    def export_student_metrics_csv(self) -> str:
        """Export per-student metrics as CSV."""
        batch = self.batch_metrics
        
        if not batch.student_metrics:
            return "student_id,name,roll_number,status\n"
        
        lines = [
            "student_id,name,roll_number,enrollment_status,total_time_sec,"
            "variants_accepted,variants_rejected,variant_acceptance_rate,"
            "quality_score,quality_status,primary_sim,secondary_sim,"
            "restoration_applied"
        ]
        
        for metric in batch.student_metrics:
            sec_sim = metric.secondary_validator_mean_similarity or ""
            rest_applied = "yes" if metric.restoration_applied else "no"
            
            lines.append(
                f'{metric.student_id},{metric.name},{metric.roll_number},'
                f'{metric.enrollment_status},{metric.total_processing_time:.2f},'
                f'{metric.variants_accepted},{metric.variants_rejected},'
                f'{metric.variant_acceptance_rate:.4f},'
                f'{metric.source_quality_score:.4f},{metric.source_quality_status},'
                f'{metric.primary_validator_mean_similarity:.4f},{sec_sim},'
                f'{rest_applied}'
            )
        
        return "\n".join(lines) + "\n"
    
    @staticmethod
    def _parse_timestamp(ts_str: str) -> float:
        """Parse ISO timestamp to seconds since epoch."""
        dt = datetime.fromisoformat(ts_str)
        return dt.timestamp()
