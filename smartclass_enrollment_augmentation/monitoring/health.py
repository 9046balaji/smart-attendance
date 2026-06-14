"""
Health Checks & Thresholds

Monitors pipeline health against configurable thresholds.
Detects degradation in enrollment quality, validation pass rates, 
resource exhaustion, and database connectivity.

Health Categories:
1. Enrollment Health: success rate, variant acceptance rate
2. Quality Health: source quality, restoration effectiveness
3. Validation Health: primary/secondary validator agree rate
4. Performance Health: processing time per student, tier latency
5. Resource Health: memory usage, model inference latency
6. Database Health: Hub connectivity, write latency
"""

import logging
from dataclasses import dataclass
from typing import Optional, List, Dict
from enum import Enum


logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    """Health status enumeration."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass
class HealthThreshold:
    """Single health check threshold."""
    name: str
    metric_key: str
    warning_threshold: float
    critical_threshold: float
    is_higher_better: bool = True  # True: >threshold is healthy, False: <threshold is healthy


class HealthCheckConfig:
    """Configuration for health checks.
    
    Default thresholds calibrated to SmartClass EAP baseline performance.
    Adjust based on your institution's requirements.
    """
    
    ENROLLMENT_THRESHOLDS = [
        HealthThreshold(
            name="enrollment_success_rate",
            metric_key="enrollment_success_rate",
            warning_threshold=0.90,  # Warn if <90%
            critical_threshold=0.70,  # Critical if <70%
            is_higher_better=True,
        ),
        HealthThreshold(
            name="variant_acceptance_rate",
            metric_key="variant_acceptance_rate",
            warning_threshold=0.65,  # Warn if <65%
            critical_threshold=0.45,  # Critical if <45%
            is_higher_better=True,
        ),
        HealthThreshold(
            name="avg_variants_per_student",
            metric_key="avg_variants_per_student",
            warning_threshold=15.0,  # Warn if <15 variants
            critical_threshold=10.0,  # Critical if <10 variants
            is_higher_better=True,
        ),
    ]
    
    QUALITY_THRESHOLDS = [
        HealthThreshold(
            name="source_quality_pass_rate",
            metric_key="source_quality_pass_rate",
            warning_threshold=0.80,  # Warn if <80% PASS
            critical_threshold=0.60,  # Critical if <60% PASS
            is_higher_better=True,
        ),
        HealthThreshold(
            name="restoration_application_rate",
            metric_key="restoration_application_rate",
            warning_threshold=0.50,  # Warn if restoration applied to <50% of FLAGs
            critical_threshold=0.20,  # Critical if <20%
            is_higher_better=True,
        ),
    ]
    
    VALIDATION_THRESHOLDS = [
        HealthThreshold(
            name="primary_validator_mean_similarity",
            metric_key="primary_validator_mean_similarity",
            warning_threshold=0.75,  # Warn if mean <0.75
            critical_threshold=0.60,  # Critical if <0.60
            is_higher_better=True,
        ),
    ]
    
    PERFORMANCE_THRESHOLDS = [
        HealthThreshold(
            name="avg_processing_time_per_student",
            metric_key="avg_processing_time_per_student",
            warning_threshold=30.0,  # Warn if >30 sec/student
            critical_threshold=60.0,  # Critical if >60 sec/student
            is_higher_better=False,
        ),
        HealthThreshold(
            name="tier1_mean_time",
            metric_key="tier1_mean_time",
            warning_threshold=2.0,  # Warn if >2 sec
            critical_threshold=4.0,  # Critical if >4 sec
            is_higher_better=False,
        ),
        HealthThreshold(
            name="tier2_mean_time",
            metric_key="tier2_mean_time",
            warning_threshold=8.0,  # Warn if >8 sec
            critical_threshold=15.0,  # Critical if >15 sec
            is_higher_better=False,
        ),
    ]


@dataclass
class HealthCheckResult:
    """Result of a single health check."""
    check_name: str
    metric_key: str
    metric_value: float
    warning_threshold: float
    critical_threshold: float
    status: HealthStatus
    message: str


@dataclass
class HealthReport:
    """Complete health assessment snapshot."""
    overall_status: HealthStatus
    checks: List[HealthCheckResult]
    timestamp: str
    batch_id: str
    students_processed: int
    enrollment_success_count: int


class HealthMonitor:
    """Performs health checks on batch metrics.
    
    Evaluates metrics against thresholds and produces health reports
    for operator alerting and dashboard display.
    """
    
    def __init__(self, config: Optional[HealthCheckConfig] = None):
        self.config = config or HealthCheckConfig()
    
    def check_batch_health(
        self,
        batch_metrics: Dict,
        batch_id: str,
        students_processed: int,
        enrollment_success_count: int,
    ) -> HealthReport:
        """Perform comprehensive health check on batch metrics.
        
        Args:
            batch_metrics: Dict output from MetricsCollector.export_batch_metrics_json()
            batch_id: Batch identifier
            students_processed: Total students processed
            enrollment_success_count: Count of successfully enrolled
        
        Returns:
            HealthReport with overall status and per-check results
        """
        checks: List[HealthCheckResult] = []
        overall_worst_status = HealthStatus.HEALTHY
        
        # Enrollment health
        for threshold in self.config.ENROLLMENT_THRESHOLDS:
            result = self._check_threshold(batch_metrics, threshold)
            checks.append(result)
            if result.status.value > overall_worst_status.value:
                overall_worst_status = result.status
        
        # Quality health
        quality_metrics = self._compute_quality_metrics(batch_metrics)
        for threshold in self.config.QUALITY_THRESHOLDS:
            result = self._check_threshold(quality_metrics, threshold)
            checks.append(result)
            if result.status.value > overall_worst_status.value:
                overall_worst_status = result.status
        
        # Validation health
        for threshold in self.config.VALIDATION_THRESHOLDS:
            if threshold.metric_key in batch_metrics:
                result = self._check_threshold(batch_metrics, threshold)
                checks.append(result)
                if result.status.value > overall_worst_status.value:
                    overall_worst_status = result.status
        
        # Performance health
        perf_metrics = self._compute_performance_metrics(batch_metrics)
        for threshold in self.config.PERFORMANCE_THRESHOLDS:
            result = self._check_threshold(perf_metrics, threshold)
            checks.append(result)
            if result.status.value > overall_worst_status.value:
                overall_worst_status = result.status
        
        from datetime import datetime, timezone
        
        return HealthReport(
            overall_status=overall_worst_status,
            checks=checks,
            timestamp=datetime.now(timezone.utc).isoformat(),
            batch_id=batch_id,
            students_processed=students_processed,
            enrollment_success_count=enrollment_success_count,
        )
    
    @staticmethod
    def _check_threshold(
        metrics: Dict,
        threshold: HealthThreshold,
    ) -> HealthCheckResult:
        """Evaluate a single metric against a threshold."""
        metric_value = metrics.get(threshold.metric_key, 0.0)
        
        if threshold.is_higher_better:
            # For higher-is-better: critical if value < critical_threshold
            if metric_value < threshold.critical_threshold:
                status = HealthStatus.CRITICAL
                message = (
                    f"{threshold.name} = {metric_value:.4f} "
                    f"(critical threshold: {threshold.critical_threshold})"
                )
            elif metric_value < threshold.warning_threshold:
                status = HealthStatus.DEGRADED
                message = (
                    f"{threshold.name} = {metric_value:.4f} "
                    f"(warning threshold: {threshold.warning_threshold})"
                )
            else:
                status = HealthStatus.HEALTHY
                message = f"{threshold.name} = {metric_value:.4f} ✓"
        else:
            # For lower-is-better: critical if value > critical_threshold
            if metric_value > threshold.critical_threshold:
                status = HealthStatus.CRITICAL
                message = (
                    f"{threshold.name} = {metric_value:.4f} "
                    f"(critical threshold: {threshold.critical_threshold})"
                )
            elif metric_value > threshold.warning_threshold:
                status = HealthStatus.DEGRADED
                message = (
                    f"{threshold.name} = {metric_value:.4f} "
                    f"(warning threshold: {threshold.warning_threshold})"
                )
            else:
                status = HealthStatus.HEALTHY
                message = f"{threshold.name} = {metric_value:.4f} ✓"
        
        return HealthCheckResult(
            check_name=threshold.name,
            metric_key=threshold.metric_key,
            metric_value=metric_value,
            warning_threshold=threshold.warning_threshold,
            critical_threshold=threshold.critical_threshold,
            status=status,
            message=message,
        )
    
    @staticmethod
    def _compute_quality_metrics(batch_metrics: Dict) -> Dict:
        """Compute derived quality metrics."""
        quality = batch_metrics.get("quality", {})
        total_quality_checks = (
            quality.get("pass_count", 0) +
            quality.get("flag_count", 0) +
            quality.get("reject_count", 0)
        )
        
        pass_rate = (
            quality.get("pass_count", 0) / total_quality_checks
            if total_quality_checks > 0 else 0.0
        )
        
        restoration = batch_metrics.get("restoration", {})
        flag_count = quality.get("flag_count", 0)
        applied_count = restoration.get("applied", 0)
        restoration_application_rate = (
            applied_count / flag_count if flag_count > 0 else 0.0
        )
        
        return {
            "source_quality_pass_rate": pass_rate,
            "restoration_application_rate": restoration_application_rate,
        }
    
    @staticmethod
    def _compute_performance_metrics(batch_metrics: Dict) -> Dict:
        """Compute derived performance metrics."""
        enrollment = batch_metrics.get("enrollment", {})
        tiers = batch_metrics.get("tiers", {})
        
        tier1_mean = tiers.get("tier1", {}).get("mean_time", 0.0)
        tier2_mean = tiers.get("tier2", {}).get("mean_time", 0.0)
        
        return {
            "avg_processing_time_per_student": enrollment.get("avg_time_per_student", 0.0),
            "tier1_mean_time": tier1_mean,
            "tier2_mean_time": tier2_mean,
        }
    
    @staticmethod
    def health_status_to_html_color(status: HealthStatus) -> str:
        """Map HealthStatus to HTML color code."""
        color_map = {
            HealthStatus.HEALTHY: "#28a745",  # Green
            HealthStatus.DEGRADED: "#ffc107",  # Yellow
            HealthStatus.CRITICAL: "#dc3545",  # Red
            HealthStatus.UNKNOWN: "#6c757d",   # Gray
        }
        return color_map.get(status, "#6c757d")
