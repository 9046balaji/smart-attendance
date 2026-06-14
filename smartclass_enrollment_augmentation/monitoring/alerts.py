"""
Alert Triggers & Notification Handlers

Manages alert rules and delivery mechanisms (email, Slack, logging).
Triggered by health check results or metric thresholds.
"""

import logging
from dataclasses import dataclass
from typing import Optional, List, Callable, Dict
from enum import Enum
from datetime import datetime, timezone


logger = logging.getLogger(__name__)


class AlertSeverity(Enum):
    """Alert severity levels."""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertChannel(Enum):
    """Alert delivery channels."""
    LOG = "log"
    EMAIL = "email"
    SLACK = "slack"
    WEBHOOK = "webhook"


@dataclass
class Alert:
    """Single alert notification."""
    severity: AlertSeverity
    title: str
    message: str
    batch_id: str
    context: Dict = None  # Additional context
    timestamp: str = None
    channel: AlertChannel = AlertChannel.LOG
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(timezone.utc).isoformat()
        if self.context is None:
            self.context = {}


class AlertHandler:
    """Base class for alert handlers."""
    
    def send(self, alert: Alert) -> bool:
        """Send alert via the configured channel.
        
        Returns:
            True if successful, False otherwise.
        """
        raise NotImplementedError()


class LogAlertHandler(AlertHandler):
    """Log alerts to application logger."""
    
    def send(self, alert: Alert) -> bool:
        """Log the alert."""
        level = {
            AlertSeverity.INFO: logging.INFO,
            AlertSeverity.WARNING: logging.WARNING,
            AlertSeverity.CRITICAL: logging.CRITICAL,
        }[alert.severity]
        
        msg = f"[{alert.batch_id}] {alert.title}: {alert.message}"
        logger.log(level, msg)
        return True


class EmailAlertHandler(AlertHandler):
    """Send alerts via email (stub)."""
    
    def __init__(self, smtp_server: str, from_addr: str, to_addrs: List[str]):
        self.smtp_server = smtp_server
        self.from_addr = from_addr
        self.to_addrs = to_addrs
    
    def send(self, alert: Alert) -> bool:
        """Send alert via email.
        
        NOTE: This is a stub. Real implementation would use smtplib.
        """
        logger.info(
            "Email alert [%s] to %s: %s — %s",
            alert.severity.value,
            self.to_addrs,
            alert.title,
            alert.message,
        )
        return True


class SlackAlertHandler(AlertHandler):
    """Send alerts to Slack (stub)."""
    
    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url
    
    def send(self, alert: Alert) -> bool:
        """Send alert to Slack.
        
        NOTE: This is a stub. Real implementation would use requests library.
        """
        logger.info(
            "Slack alert [%s]: %s — %s",
            alert.severity.value,
            alert.title,
            alert.message,
        )
        return True


class AlertManager:
    """Centralized alert management.
    
    Routes alerts to configured handlers based on severity and channel.
    """
    
    def __init__(self):
        self.handlers: Dict[AlertChannel, AlertHandler] = {
            AlertChannel.LOG: LogAlertHandler(),
        }
    
    def register_handler(self, channel: AlertChannel, handler: AlertHandler) -> None:
        """Register an alert handler for a channel."""
        self.handlers[channel] = handler
        logger.info("Registered alert handler for channel: %s", channel.value)
    
    def create_alert(
        self,
        severity: AlertSeverity,
        title: str,
        message: str,
        batch_id: str,
        context: Optional[Dict] = None,
        channel: AlertChannel = AlertChannel.LOG,
    ) -> Alert:
        """Create and dispatch an alert."""
        alert = Alert(
            severity=severity,
            title=title,
            message=message,
            batch_id=batch_id,
            context=context or {},
            channel=channel,
        )
        
        # Always log
        self.handlers[AlertChannel.LOG].send(alert)
        
        # Send via specified channel if available
        if channel in self.handlers and channel != AlertChannel.LOG:
            self.handlers[channel].send(alert)
        
        return alert
    
    # ─────────────────────────────────────────────────────────────────
    # ALERT FACTORIES (convenience methods)
    # ─────────────────────────────────────────────────────────────────
    
    def alert_enrollment_degradation(
        self,
        batch_id: str,
        success_rate: float,
        min_threshold: float,
    ) -> Alert:
        """Alert: enrollment success rate below threshold."""
        return self.create_alert(
            severity=AlertSeverity.WARNING,
            title="Enrollment Success Rate Degradation",
            message=(
                f"Enrollment success rate is {success_rate:.1%}, "
                f"below warning threshold {min_threshold:.1%}"
            ),
            batch_id=batch_id,
            context={
                "success_rate": success_rate,
                "threshold": min_threshold,
            },
        )
    
    def alert_variant_acceptance_low(
        self,
        batch_id: str,
        acceptance_rate: float,
        min_threshold: float,
    ) -> Alert:
        """Alert: variant acceptance rate below threshold."""
        return self.create_alert(
            severity=AlertSeverity.WARNING,
            title="Low Variant Acceptance Rate",
            message=(
                f"Variant acceptance rate is {acceptance_rate:.1%}, "
                f"below threshold {min_threshold:.1%}"
            ),
            batch_id=batch_id,
            context={
                "acceptance_rate": acceptance_rate,
                "threshold": min_threshold,
            },
        )
    
    def alert_performance_degradation(
        self,
        batch_id: str,
        metric_name: str,
        current_value: float,
        threshold: float,
    ) -> Alert:
        """Alert: performance metric exceeds threshold."""
        return self.create_alert(
            severity=AlertSeverity.WARNING,
            title=f"Performance Degradation: {metric_name}",
            message=(
                f"{metric_name} is {current_value:.2f}, "
                f"exceeds threshold {threshold:.2f}"
            ),
            batch_id=batch_id,
            context={
                "metric": metric_name,
                "value": current_value,
                "threshold": threshold,
            },
        )
    
    def alert_database_failure(
        self,
        batch_id: str,
        error: str,
    ) -> Alert:
        """Alert: critical database failure."""
        return self.create_alert(
            severity=AlertSeverity.CRITICAL,
            title="Database Connection Failure",
            message=f"Hub database write failed: {error}",
            batch_id=batch_id,
            context={"error": str(error)},
        )
    
    def alert_validation_conflict(
        self,
        batch_id: str,
        student_id: str,
        primary_result: bool,
        secondary_result: Optional[bool],
    ) -> Alert:
        """Alert: primary and secondary validators disagree."""
        if secondary_result is None:
            return None
        
        return self.create_alert(
            severity=AlertSeverity.WARNING,
            title="Validator Disagreement",
            message=(
                f"Student {student_id}: Primary={primary_result}, "
                f"Secondary={secondary_result} (mismatch)"
            ),
            batch_id=batch_id,
            context={
                "student_id": student_id,
                "primary_result": primary_result,
                "secondary_result": secondary_result,
            },
        )
    
    def alert_tier_failure_rate(
        self,
        batch_id: str,
        tier_name: str,
        failure_rate: float,
        threshold: float,
    ) -> Alert:
        """Alert: tier failure rate exceeds threshold."""
        return self.create_alert(
            severity=AlertSeverity.WARNING,
            title=f"High Failure Rate in {tier_name}",
            message=(
                f"{tier_name} failure rate is {failure_rate:.1%}, "
                f"exceeds threshold {threshold:.1%}"
            ),
            batch_id=batch_id,
            context={
                "tier": tier_name,
                "failure_rate": failure_rate,
                "threshold": threshold,
            },
        )
    
    def alert_source_quality_issue(
        self,
        batch_id: str,
        student_id: str,
        quality_status: str,
        quality_score: float,
    ) -> Alert:
        """Alert: source image quality concern."""
        return self.create_alert(
            severity=AlertSeverity.INFO,
            title=f"Source Quality Alert: {quality_status}",
            message=(
                f"Student {student_id}: quality status={quality_status}, "
                f"score={quality_score:.4f}"
            ),
            batch_id=batch_id,
            context={
                "student_id": student_id,
                "status": quality_status,
                "score": quality_score,
            },
        )


class AlertRuleEngine:
    """Rule-based alert triggering.
    
    Evaluates metrics against configurable rules and triggers alerts.
    """
    
    def __init__(self, alert_manager: AlertManager):
        self.alert_manager = alert_manager
        self.rules: List[Callable] = []
    
    def add_rule(self, rule_func: Callable) -> None:
        """Register an alert rule function.
        
        Rule function signature:
            def rule(metrics: Dict, batch_id: str) -> Optional[Alert]
        """
        self.rules.append(rule_func)
    
    def evaluate_batch(self, metrics: Dict, batch_id: str) -> List[Alert]:
        """Evaluate all rules against batch metrics.
        
        Returns:
            List of triggered alerts.
        """
        alerts = []
        for rule in self.rules:
            try:
                alert = rule(metrics, batch_id)
                if alert is not None:
                    alerts.append(alert)
            except Exception as e:
                logger.error("Alert rule evaluation failed: %s", e)
        
        return alerts
