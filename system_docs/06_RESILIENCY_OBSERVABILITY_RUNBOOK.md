# Operations & Resiliency Guide: Checkpoint Ledger, Telemetry & Disaster Recovery

## 1. Write-Ahead Checkpoint Ledger Architecture (`CheckpointManager`)

The **Checkpoint Ledger Engine** provides atomic state tracking for high-volume batch enrollments, enabling zero-loss crash recovery (`--resume`) across system restarts or GPU hardware preemptions.

```mermaid
stateDiagram-v2
    [*] --> QUEUED: Batch Manifest Ingested
    
    QUEUED --> DETECTED: Stage 1 Completed (SCRFD Detection & Landmark Align)
    QUEUED --> FAILED: Photo Unreadable / Bad File

    DETECTED --> AUGMENTED: Stage 2 Completed (23 Variants Generated)
    DETECTED --> FAILED: Anti-Spoof Rejection

    AUGMENTED --> EMBEDDED: Stage 3 & 4 Completed (AdaFace Extraction & Sub-Centers Clustered)
    AUGMENTED --> FAILED: Cosine Quality Gate Failure (< 15 Valid Vectors)

    EMBEDDED --> COMMITTED: PostgreSQL pgvector Binary COPY Insert Completed
    EMBEDDED --> FAILED: Database Write Connection Timeout

    COMMITTED --> [*]: Student Successfully Enrolled
    FAILED --> [*]: Moved to Dead Letter Queue (DLQ)
```

### 1.1 State Transition Definitions
- **`QUEUED`**: Student record ingested into queue buffer.
- **`DETECTED`**: Face cropped to $112 \times 112$ and passed liveness check ($S_{\text{live}} \ge 0.85$).
- **`AUGMENTED`**: 23 synthetic variants generated and validated against anchor photo ($S_{\text{cosine}} \ge 0.48$).
- **`EMBEDDED`**: Spherical K-Means ($k=3$) generated unit sub-center centroids.
- **`COMMITTED`**: Sub-centers written to PostgreSQL `face_embedding` via binary `COPY`.

---

## 2. Observability & Telemetry Architecture

### 2.1 Core Prometheus Metric Specifications

```
# HELP eap_pipeline_student_duration_seconds Latency of per-student processing through EAP pipeline.
# TYPE eap_pipeline_student_duration_seconds histogram
eap_pipeline_student_duration_seconds_bucket{stage="detection",le="0.05"} 142
eap_pipeline_student_duration_seconds_bucket{stage="augmentation",le="0.15"} 350
eap_pipeline_student_duration_seconds_bucket{stage="embedding",le="0.25"} 360

# HELP eap_detection_failure_total Total count of face detection or anti-spoofing failures.
# TYPE eap_detection_failure_total counter
eap_detection_failure_total{reason="NO_FACE_DETECTED"} 4
eap_detection_failure_total{reason="SPOOF_CLASSIFIED"} 1

# HELP eap_variant_acceptance_rate Percentage of generated variants passing quality gate.
# TYPE eap_variant_acceptance_rate gauge
eap_variant_acceptance_rate{student_id="c4b9e280-9046-4b2a-8f12-32a104bc9012"} 0.958

# HELP eap_pgvector_bulk_write_latency_ms Bulk binary COPY write latency to PostgreSQL pgvector.
# TYPE eap_pgvector_bulk_write_latency_ms summary
eap_pgvector_bulk_write_latency_ms{quantiles="0.99"} 12.4
```

### 2.2 Alertmanager Configuration (`alertmanager.yml`)

```yaml
global:
  resolve_timeout: 5m

route:
  group_by: ['alertname', 'cluster', 'service']
  group_wait: 10s
  group_interval: 1m
  repeat_interval: 4h
  receiver: 'slack-ops-channel'

receivers:
  - name: 'slack-ops-channel'
    slack_configs:
      - channel: '#smartclass-alerts'
        send_resolved: true
        title: '🚨 [EAP ALERT] {{ .CommonAnnotations.summary }}'
        text: '{{ .CommonAnnotations.description }}'

inhibit_rules:
  - source_match:
      severity: 'critical'
    target_match:
      severity: 'warning'
    equal: ['alertname', 'cluster', 'service']
```

---

## 3. Standard Operating Runbooks (SOP)

### SOP-01: Executing Batch Student Enrollment
```bash
# Execute batch enrollment pipeline on GPU worker node
python -m smartclass_enrollment_augmentation.enroll \
  --manifest /data/manifests/2026_cse_a.csv \
  --photos-zip /data/archives/2026_cse_a_photos.zip \
  --batch-id bch_9046_2026 \
  --workers 8 \
  --gpu-id 0
```

### SOP-02: Crash Recovery & Zero-Loss Resume
```bash
# In the event of a power outage or worker interruption, resume execution atomically
python -m smartclass_enrollment_augmentation.enroll \
  --manifest /data/manifests/2026_cse_a.csv \
  --photos-zip /data/archives/2026_cse_a_photos.zip \
  --batch-id bch_9046_2026 \
  --resume
```

### SOP-03: Compiling Edge FAISS Bundle for Classroom Deployments
```bash
# Trigger CLI edge compiler for CSE Section A cohort
python -m smartclass_enrollment_augmentation.edge_compiler \
  --cohort 2026_CSE_A \
  --quantization SQ8 \
  --output-dir /data/bundles/ \
  --encrypt \
  --key-env EAP_FAISS_ENCRYPTION_KEY
```

### SOP-04: Executing DPDP Act Hard-Delete Biometric Purge
```bash
# Execute compliance vector purge for requesting student UUID
python -m smartclass_enrollment_augmentation.purge \
  --student-id "c4b9e280-9046-4b2a-8f12-32a104bc9012" \
  --compliance-reason "DPDP_ACT_2023_RIGHT_TO_BE_FORGOTTEN" \
  --operator-id "DPO_OFFICER_9046"
```
