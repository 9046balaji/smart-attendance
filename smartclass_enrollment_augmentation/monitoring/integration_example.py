"""
Integration Example

Shows how to integrate the monitoring system into the main EAP pipeline.
"""

import logging
import os
import time
from datetime import datetime
from monitoring.metrics import MetricsCollector
from monitoring.health import HealthMonitor
from monitoring.profiler import Profiler
from monitoring.alerts import AlertManager, AlertSeverity
from monitoring.dashboard import generate_html_dashboard, generate_json_dashboard


logger = logging.getLogger(__name__)


def setup_monitoring(batch_id: str, csv_source: str, output_dir: str):
    """Set up monitoring for a batch enrollment.
    
    Returns:
        Tuple of (metrics_collector, profiler, health_monitor, alert_manager)
    """
    
    # Initialize collectors
    metrics_collector = MetricsCollector(batch_id=batch_id, csv_source=csv_source)
    profiler = Profiler()
    health_monitor = HealthMonitor()
    alert_manager = AlertManager()
    
    logger.info(
        "Monitoring initialized for batch %s → %s",
        batch_id, output_dir,
    )
    
    return metrics_collector, profiler, health_monitor, alert_manager


def finalize_monitoring(
    metrics_collector: MetricsCollector,
    profiler: Profiler,
    health_monitor: HealthMonitor,
    alert_manager: AlertManager,
    output_dir: str,
) -> Dict:
    """Finalize monitoring and generate reports.
    
    Returns:
        Dict with paths to all generated reports.
    """
    
    # Finalize metrics and profiler
    metrics_collector.finalize_batch()
    profiler.finalize()
    
    # Export metrics
    batch_metrics_json = metrics_collector.export_batch_metrics_json()
    batch_metrics_csv = metrics_collector.export_student_metrics_csv()
    profiler_summary = profiler.export_summary()
    
    # Health check
    health_report = health_monitor.check_batch_health(
        batch_metrics=batch_metrics_json,
        batch_id=metrics_collector.batch_id,
        students_processed=metrics_collector.batch_metrics.total_students,
        enrollment_success_count=metrics_collector.batch_metrics.successfully_enrolled,
    )
    health_report_dict = {
        "overall_status": health_report.overall_status.value,
        "checks": [
            {
                "check_name": c.check_name,
                "status": c.status.value,
                "message": c.message,
            }
            for c in health_report.checks
        ],
    }
    
    # Generate dashboards
    os.makedirs(output_dir, exist_ok=True)
    
    html_path = generate_html_dashboard(
        batch_metrics=batch_metrics_json,
        health_report=health_report_dict,
        profiler_summary=profiler_summary,
        output_path=os.path.join(output_dir, "monitoring_dashboard.html"),
    )
    
    json_path = generate_json_dashboard(
        batch_metrics=batch_metrics_json,
        health_report=health_report_dict,
        profiler_summary=profiler_summary,
        output_path=os.path.join(output_dir, "monitoring_dashboard.json"),
    )
    
    # Write CSV
    csv_path = os.path.join(output_dir, "student_metrics.csv")
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write(batch_metrics_csv)
    
    logger.info(
        "Monitoring reports generated:\n"
        "  HTML: %s\n"
        "  JSON: %s\n"
        "  CSV:  %s",
        html_path, json_path, csv_path,
    )
    
    return {
        "html_dashboard": html_path,
        "json_dashboard": json_path,
        "student_metrics_csv": csv_path,
        "health_status": health_report.overall_status.value,
    }


# Example usage in orchestrator:
#
# def enroll_batch(self, csv_path, output_dir, resume=False, save_variants_dir=None):
#     batch_id = f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
#     
#     # Initialize monitoring
#     metrics, profiler, health, alerts = setup_monitoring(
#         batch_id=batch_id,
#         csv_source=csv_path,
#         output_dir=output_dir,
#     )
#     
#     students = list(load_student_csv(csv_path))
#     total = len(students)
#     
#     for idx, student in enumerate(tqdm(range(total))):
#         student_id = student["student_id"]
#         
#         # Start monitoring for this student
#         metrics.start_student(student_id, student.get("name", ""), student.get("roll_number", ""))
#         profiler.start_student_profile(student_id, student.get("name", ""))
#         
#         start_time = time.time()
#         
#         try:
#             # --- Preprocessing ---
#             tier_start = time.time()
#             result = self.preprocessor.preprocess(img)
#             tier_elapsed = time.time() - tier_start
#             metrics.record_quality_assessment(result.quality.confidence, result.quality.status)
#             
#             # --- Tier-1 ---
#             tier_start = time.time()
#             tier1_variants = self.tier1.augment(aligned_face)
#             tier_elapsed = time.time() - tier_start
#             metrics.record_tier_metric("tier1", len(tier1_variants), tier_elapsed)
#             profiler.record_tier_call("tier1", tier_elapsed, len(tier1_variants))
#             
#             # --- Tier-2 ---
#             if self.tier2:
#                 tier_start = time.time()
#                 tier2_variants = self.tier2.augment(aligned_face)
#                 tier_elapsed = time.time() - tier_start
#                 metrics.record_tier_metric("tier2", len(tier2_variants), tier_elapsed)
#                 profiler.record_tier_call("tier2", tier_elapsed, len(tier2_variants))
#             
#             # --- Validation ---
#             val_start = time.time()
#             accepted, rejected = self.validator.batch_validate(source_embedding, all_candidates)
#             val_elapsed = time.time() - val_start
#             
#             similarities = [sim for _, _, sim in accepted]
#             mean_sim = np.mean(similarities) if similarities else 0.0
#             metrics.record_validation_metrics(
#                 len(accepted), len(rejected),
#                 primary_mean_sim=mean_sim,
#                 time_taken=val_elapsed,
#             )
#             profiler.record_tier_call("validation", val_elapsed, len(accepted) + len(rejected))
#             
#             # --- Hub Write ---
#             if self._db:
#                 hub_start = time.time()
#                 count = self._db.add_face_embeddings(...)
#                 hub_elapsed = time.time() - hub_start
#                 metrics.record_hub_write(hub_elapsed, count)
#             
#             # End student metrics
#             metrics.end_student(status="SUCCESS")
#             profiler.end_student_profile(status="SUCCESS")
#             
#         except Exception as e:
#             metrics.end_student(status="FAILED", error=str(e))
#             profiler.end_student_profile(status="FAILED", error=str(e))
#             alerts.create_alert(
#                 severity=AlertSeverity.WARNING,
#                 title="Student Enrollment Failed",
#                 message=f"Student {student_id}: {str(e)}",
#                 batch_id=batch_id,
#             )
#     
#     # Finalize and generate reports
#     reports = finalize_monitoring(
#         metrics, profiler, health, alerts,
#         output_dir=os.path.join(output_dir, "monitoring"),
#     )
#     
#     logger.info("Batch enrollment complete. Reports: %s", reports)
