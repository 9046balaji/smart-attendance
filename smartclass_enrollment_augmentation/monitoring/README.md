# SmartClass EAP Monitoring System

Comprehensive, modular monitoring framework for the Enrollment Augmentation Pipeline. Tracks pipeline health, enrollment metrics, performance, and provides actionable insights.

## 📁 Module Structure

```
monitoring/
├── __init__.py              # Package initialization
├── metrics.py               # Metrics collection & tracking
├── health.py                # Health checks & thresholds
├── profiler.py              # Per-tier & per-student profiling
├── alerts.py                # Alert triggers & notifications
├── dashboard.py             # HTML/JSON dashboard generation
├── aggregator.py            # Log aggregation & analysis
└── integration_example.py   # Integration guide for orchestrator
```

## 🎯 Module Overview

### `metrics.py` — Metrics Collection
Collects enrollment metrics at two levels:

- **Per-Student Metrics** (`PerStudentMetrics`): timing, variants, quality scores, validation results, restoration outcomes
- **Batch Metrics** (`BatchMetrics`): aggregate enrollment rates, variant acceptance, tier performance, tier-level aggregation
- **Tier Metrics** (`TierMetrics`): success rate, latency distribution, variant output per tier
- **Resource Metrics** (`ResourceMetrics`): memory, CPU, inference latency

**Key API:**
```python
collector = MetricsCollector(batch_id="batch_001", csv_source="students.csv")

# Per-student lifecycle
collector.start_student("S001", "Arun Kumar", "R042")
collector.record_tier_metric("tier1", variants=8, time_taken=2.1)
collector.record_validation_metrics(accepted=25, rejected=3, primary_mean_sim=0.78)
collector.end_student(status="SUCCESS")

# Export
batch_json = collector.export_batch_metrics_json()
student_csv = collector.export_student_metrics_csv()
```

---

### `health.py` — Health Checks
Monitors pipeline health against configurable thresholds.

**Health Categories:**
1. **Enrollment Health**: success rate, variant acceptance rate, avg variants per student
2. **Quality Health**: source quality pass rate, restoration effectiveness
3. **Performance Health**: processing time per student, tier latency
4. **Validation Health**: primary validator confidence (add secondary agreement checks)

**Default Thresholds (calibrated to SmartClass baseline):**
- Enrollment success rate: ⚠️ <90%, 🔴 <70%
- Variant acceptance rate: ⚠️ <65%, 🔴 <45%
- Processing time/student: ⚠️ >30s, 🔴 >60s
- Tier1 latency: ⚠️ >2s, 🔴 >4s
- Tier2 latency: ⚠️ >8s, 🔴 >15s

**Key API:**
```python
monitor = HealthMonitor()
health_report = monitor.check_batch_health(
    batch_metrics=batch_json,
    batch_id="batch_001",
    students_processed=1000,
    enrollment_success_count=950,
)
# health_report.overall_status → HEALTHY, DEGRADED, or CRITICAL
```

---

### `profiler.py` — Performance Profiling
Per-tier and per-student profiling with percentile analysis.

**Outputs:**
- Latency distribution (min, mean, p50, p95, p99)
- Tier success rates & variant output distribution
- Bottleneck detection (slowest N tiers)
- High-failure tier detection

**Key API:**
```python
profiler = Profiler()

profiler.start_student_profile("S001", "Arun Kumar")
profiler.record_tier_call("tier1", latency=2.1, variant_count=8)
profiler.record_tier_call("tier2", latency=7.5, variant_count=12)
profiler.end_student_profile(status="SUCCESS")

summary = profiler.export_summary()
bottlenecks = profiler.get_bottleneck_tiers(top_n=3)  # Slowest 3 tiers
```

---

### `alerts.py` — Alert Management
Rule-based alerting with pluggable delivery channels.

**Alert Channels:**
- `AlertChannel.LOG` — Application logger
- `AlertChannel.EMAIL` — Email notifications (stub)
- `AlertChannel.SLACK` — Slack webhook (stub)
- `AlertChannel.WEBHOOK` — Generic HTTP webhook (stub)

**Severity Levels:**
- `AlertSeverity.INFO` — Informational
- `AlertSeverity.WARNING` — Degradation detected
- `AlertSeverity.CRITICAL` — System failure

**Key API:**
```python
alert_mgr = AlertManager()

# Register handlers
alert_mgr.register_handler(
    AlertChannel.SLACK,
    SlackAlertHandler(webhook_url="https://hooks.slack.com/...")
)

# Dispatch alerts
alert_mgr.alert_enrollment_degradation(
    batch_id="batch_001",
    success_rate=0.65,
    min_threshold=0.90,
)

alert_mgr.alert_database_failure(
    batch_id="batch_001",
    error="Connection timeout to Hub database",
)
```

---

### `dashboard.py` — Dashboard Generation
Produces HTML and JSON dashboards for monitoring visualization.

**HTML Dashboard Includes:**
- Key metrics cards (enrollment rate, variant acceptance, quality pass rate, processing time)
- Tier performance table (invocations, success rate, latency percentiles)
- Validation & quality summary
- Health status panel
- Performance bottleneck detection
- Timestamps and batch ID

**JSON Dashboard Includes:**
- Complete batch metrics
- Health report
- Profiler summary
- Suitable for automation/alerting systems

**Key API:**
```python
html_path = generate_html_dashboard(
    batch_metrics=batch_json,
    health_report=health_dict,
    profiler_summary=profiler_summary,
    output_path="monitoring_dashboard.html",
)

json_path = generate_json_dashboard(
    batch_metrics=batch_json,
    health_report=health_dict,
    profiler_summary=profiler_summary,
    output_path="monitoring_dashboard.json",
)
```

---

### `aggregator.py` — Log Aggregation
Reads audit logs and aggregates metrics across multiple batches.

**Features:**
- Audit log parsing (DPDP-compliant JSON-lines format)
- Event filtering (type, date range, student ID hash)
- Batch report loading from directory
- Cross-batch statistics (min/max/mean/percentiles)
- Tier performance comparison across batches

**Key API:**
```python
# Audit log analysis
audit_reader = AuditLogReader("faiss_bundle/audit_log.jsonl")
enrollment_events = audit_reader.get_enrollment_events()
batch_summary = audit_reader.get_batch_summary()

# Metrics aggregation
agg = MetricsAggregator()
agg.load_batch_reports_from_dir("faiss_bundle/monitoring/")
stats = agg.compute_statistics()
tier_comparison = agg.get_tier_performance_comparison()
agg.export_summary_report("monitoring_summary.json")
```

---

### `integration_example.py` — Integration Guide
Shows how to wire monitoring into the main orchestrator.

**Typical Integration Pattern:**

```python
# Initialize monitoring
metrics, profiler, health, alerts = setup_monitoring(
    batch_id="batch_001",
    csv_source="students.csv",
    output_dir="faiss_bundle",
)

# During enrollment loop
for student in students:
    metrics.start_student(student_id, name, roll_number)
    profiler.start_student_profile(student_id, name)
    
    try:
        # ... augmentation tiers ...
        metrics.record_tier_metric("tier1", variants=8, time_taken=2.1)
        # ... validation ...
        metrics.record_validation_metrics(...)
        metrics.end_student(status="SUCCESS")
    except Exception as e:
        metrics.end_student(status="FAILED", error=str(e))
        alerts.create_alert(AlertSeverity.WARNING, ...)

# After batch complete
reports = finalize_monitoring(
    metrics, profiler, health, alerts,
    output_dir="faiss_bundle/monitoring",
)
# → Generates HTML/JSON dashboards, health report, CSV export
```

---

## 📊 Output Files

After a batch enrollment, the monitoring system generates:

```
faiss_bundle/
├── monitoring/
│   ├── monitoring_dashboard.html      # Interactive HTML dashboard
│   ├── monitoring_dashboard.json      # Structured metrics (for automation)
│   └── student_metrics.csv            # Per-student spreadsheet export
├── audit_log.jsonl                    # DPDP-compliant audit trail
└── enrollment_report.html             # Enrollment-specific report (from main pipeline)
```

---

## 🎨 Color-Coded Health Indicators

- 🟢 **#28a745** — Healthy (metric within threshold)
- 🟡 **#ffc107** — Degraded (metric in warning zone)
- 🔴 **#dc3545** — Critical (metric below critical threshold)
- ⚫ **#6c757d** — Unknown (insufficient data)

---

## 🚀 Quick Start

1. **In your orchestrator**, add monitoring initialization:
   ```python
   from monitoring import setup_monitoring, finalize_monitoring
   
   metrics, profiler, health, alerts = setup_monitoring(
       batch_id=f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
       csv_source=csv_path,
       output_dir=output_dir,
   )
   ```

2. **Record metrics during enrollment**:
   ```python
   metrics.start_student(student_id, name, roll_number)
   metrics.record_tier_metric("tier1", variants=8, time_taken=2.1)
   metrics.record_validation_metrics(accepted=25, rejected=3, primary_mean_sim=0.78)
   metrics.end_student(status="SUCCESS")
   ```

3. **Finalize and generate reports**:
   ```python
   reports = finalize_monitoring(
       metrics, profiler, health, alerts,
       output_dir=os.path.join(output_dir, "monitoring"),
   )
   logger.info("Reports: %s", reports)
   ```

4. **Open `monitoring_dashboard.html` in a browser** to visualize enrollment metrics, health status, and bottlenecks.

---

## 🔧 Configuration

Edit thresholds in `health.py`:

```python
class HealthCheckConfig:
    ENROLLMENT_THRESHOLDS = [
        HealthThreshold(
            name="enrollment_success_rate",
            metric_key="enrollment_success_rate",
            warning_threshold=0.90,     # Adjust based on your institution
            critical_threshold=0.70,
            is_higher_better=True,
        ),
        # ... more thresholds ...
    ]
```

---

## 📝 License

Part of SmartClass EAP. Refer to main project license.
