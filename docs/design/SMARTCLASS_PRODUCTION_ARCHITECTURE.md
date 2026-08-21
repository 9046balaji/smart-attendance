# SmartClass — Production Architecture

**Scope assumption, stated explicitly because sizing decisions below depend on it:** up to 300 classrooms across a campus network, ~15,000 enrolled students, ~150 concurrent camera streams at peak (class-change periods), single primary region with a warm standby region for DR. Adjust the sizing numbers (not the architecture) if actual scale differs materially — the note at each layer explains what changes and why.

---

## 1. Technology stack (pinned, not "or")

| Concern | Choice | Why this one, not an alternative |
|---|---|---|
| Container orchestration | Kubernetes 1.30+ (EKS/GKE managed control plane) | Managed control plane removes an entire operational surface; self-managed K8s buys nothing here. |
| Message bus | Apache Kafka (MSK/Confluent Cloud managed) | Partitioned topics keyed by `camera_id`/`student_id` are the mechanism that gives per-entity isolation throughout this design — Redis Streams (used in the original system) doesn't give you consumer-group rebalancing or long retention for replay/audit. |
| Relational + vector store | PostgreSQL 16 + pgvector 0.7, managed (RDS/Cloud SQL) | Single system for relational + vector data at this scale (see §7 for the scale argument in detail). Primary + 2 read replicas. |
| Cache / ephemeral state | Redis 7 (ElastiCache/Memorystore), cluster mode | Track state (§5), config cache, rate-limit counters. |
| Object storage | S3/GCS, versioned, lifecycle-tiered | Enrollment videos, face crops, model artifacts, DB backups. |
| Secrets | AWS Secrets Manager / GCP Secret Manager | Never environment variables or files in images. |
| Encryption keys | AWS KMS / GCP Cloud KMS, envelope encryption | Every data store below encrypts at rest through this — no application-level "maybe encrypt" logic to get wrong. |
| Service mesh | Linkerd | mTLS between every internal service without each service implementing its own TLS handling; lighter operational footprint than Istio for a system this size. |
| API gateway | Kong / cloud-native equivalent (API Gateway + Cognito/Auth0 if buying, Kong if running it) | AuthN/Z, rate limiting, WAF in one place — not per-route logic. |
| GPU inference serving | NVIDIA Triton Inference Server | Batches requests across models automatically; one serving layer for detection, recognition, and liveness models instead of hand-rolled ONNX Runtime session pools in application code. |
| Media ingestion | MediaMTX (self-hosted) fronting RTSP, or Kinesis Video Streams if fully managed is preferred | MediaMTX is lighter-weight and gives direct RTSP control; KVS trades that control for zero-ops. Pick per how much streaming-infra ownership you want — this is the one real "your call" in this table. |
| Observability | Prometheus + Grafana + Loki (logs) + Tempo (traces), or the managed equivalent (Grafana Cloud) | Single vendor for metrics/logs/traces avoids correlation-ID plumbing across three separate SaaS tools. |
| CI/CD | GitHub Actions → Argo CD (GitOps) | Deploys are a git merge, not a manual `kubectl apply` — this is what makes the rolling-deploy/health-check story in §9 actually true rather than aspirational. |

---

## 2. Network topology

```
                        ┌────────────────────────────┐
                        │   Region: ap-south-1        │
                        │   (primary)                 │
  Site VPN concentrator │  ┌──────────────────────┐  │      ┌─────────────────────┐
  (per-campus WireGuard)│  │  VPC 10.20.0.0/16     │  │      │ Region: ap-southeast-1│
         │              │  │                        │  │      │ (warm standby)        │
  ┌──────┴──────┐       │  │  ┌─────────────────┐  │  │      │  RDS read replica     │
  │ Campus relay│───────┼─▶│  │ Public subnet:  │  │  │      │  S3 CRR target        │
  │ (per site)  │  RTSP │  │  │ API GW, ingress │  │  │      │  Cold K8s cluster,    │
  └─────────────┘ over  │  │  └────────┬────────┘  │  │      │  scaled to zero,      │
                  tunnel│  │           │           │  │      │  promoted on failover │
                        │  │  ┌────────▼────────┐  │  │      └─────────────────────┘
                        │  │  │ Private subnet: │  │  │
                        │  │  │ K8s node pools  │  │  │
                        │  │  │ (CPU + GPU)     │  │  │
                        │  │  └────────┬────────┘  │  │
                        │  │           │           │  │
                        │  │  ┌────────▼────────┐  │  │
                        │  │  │ Data subnet:    │  │  │
                        │  │  │ RDS, ElastiCache│  │  │
                        │  │  │ (no internet    │  │  │
                        │  │  │  route)         │  │  │
                        │  │  └─────────────────┘  │  │
                        │  └──────────────────────┘  │
                        └────────────────────────────┘
```

Node pools, primary region:
- **`gpu-inference`**: GPU-backed (e.g., L4 or T4 class — inference, not training), autoscaling 3-40 nodes on GPU-utilization + queue-depth metrics. Runs Triton serving detection/recognition/liveness models.
- **`cpu-services`**: general compute, autoscaling 5-30 nodes. Runs FastAPI backend, Kafka consumers, evidence-fusion service, media gateway.
- **`gpu-training`** (enrollment-side only, scaled to zero when idle): spun up for the LVFace-class backbone fine-tuning jobs (§8), torn down after.

---

## 3. Data model (core schema, abbreviated to what matters architecturally)

```sql
-- Identity vectors live alongside the relational data they're looked up against.
CREATE TABLE face_embeddings (
    id              BIGSERIAL PRIMARY KEY,
    student_id      BIGINT NOT NULL REFERENCES students(id),
    section_id      BIGINT NOT NULL REFERENCES sections(id),
    model_name      TEXT NOT NULL,             -- 'adaface_ir18' | 'arcface' | 'mobilefacenet' | 'lvface_vitl'
    sub_center      SMALLINT NOT NULL,         -- 0=frontal, 1=left, 2=right
    embedding       vector(512) NOT NULL,
    session_version INT NOT NULL DEFAULT 1,    -- incremented, never overwritten (temporal history preserved)
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Partial index per section keeps each classroom's search scoped and fast,
-- functionally replacing the original file-per-section FAISS design.
CREATE INDEX idx_face_embeddings_section_active
    ON face_embeddings USING hnsw (embedding vector_cosine_ops)
    WHERE is_active = TRUE;

CREATE TABLE attendance_events (
    id              BIGSERIAL PRIMARY KEY,
    event_hash      TEXT NOT NULL UNIQUE,      -- SHA-256(device_id||room_id||student_id||session_id||camera_id||ts)
    student_id      BIGINT NOT NULL REFERENCES students(id),
    session_id      BIGINT NOT NULL REFERENCES sessions(id),
    camera_id       TEXT NOT NULL,
    confidence      REAL NOT NULL,
    evidence_frame_count SMALLINT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
)
-- Idempotent write path:
-- INSERT ... ON CONFLICT (event_hash) DO UPDATE SET confidence = GREATEST(attendance_events.confidence, EXCLUDED.confidence);

CREATE TABLE refresh_tokens (
    jti             UUID PRIMARY KEY,
    user_id         BIGINT NOT NULL,
    revoked_at      TIMESTAMPTZ,               -- checked on EVERY refresh, not just written on rotation
    expires_at      TIMESTAMPTZ NOT NULL
);
```

## 4. Message contracts (Kafka topics)

```jsonc
// topic: raw_frames  (partitioned by camera_id, retention 1h — this is a buffer, not a log)
{
  "camera_id": "room-204-cam-1",
  "site_id": "campus-main",
  "frame_ts": "2026-07-05T09:12:03.114Z",
  "frame_ref": "s3://smartclass-frames/2026/07/05/room-204-cam-1/1720170723114.jpg",
  "schema_version": 1
}

// topic: attendance_events  (partitioned by student_id, retention 30d for audit replay)
{
  "event_hash": "b7e2...",
  "student_id": 88213,
  "session_id": 44120,
  "camera_id": "room-204-cam-1",
  "device_signature": "hmac-sha256:...",     // verified against the sending site's registered key before processing
  "confidence": 0.71,
  "evidence_frame_count": 8,
  "occurred_at": "2026-07-05T09:12:07.900Z",
  "schema_version": 1
}
```

Schema registry (Confluent Schema Registry or equivalent) enforces backward-compatible evolution — a producer on an older `schema_version` must not be able to break a consumer expecting a newer one. `schema_version` is mandatory on every message for exactly this reason.

---

## 5. Component specs

### Detection & Tracking service
- **Replicas:** HPA 4–20, target 70% GPU utilization.
- **Resource request/limit:** 1 GPU (fractional via MIG if supported), 4 vCPU, 8Gi memory per pod.
- **Model serving:** SCRFD via Triton, dynamic batching window 10ms, max batch 32.
- **Tracker:** BoT-SORT-ReID, track state in Redis keyed `track:{camera_id}:{track_id}`, TTL 30s (a track not updated in 30s is presumed lost, not leaked forever).
- **Failure mode:** if Redis is unreachable, fall back to in-memory track state for that pod only (degraded — tracks won't survive a pod restart) and emit a `track_state_degraded` metric; do not drop frames outright.

### Recognition Ensemble service
- **Replicas:** HPA 4–16, target queue depth < 200ms wait time.
- **Batching:** cross-camera batching window 50ms or 64 faces, whichever comes first — tunable, this is the single biggest throughput lever in the system.
- **Model serving:** AdaFace/ArcFace/MobileFaceNet/LVFace all served from the same Triton instance, one ensemble call per face crop.
- **Failure mode:** if the LVFace model pod is unavailable, degrade to the 3-model ensemble and flag results with `degraded_ensemble: true` rather than blocking — full outage should reduce confidence, not reduce availability.

### Identity Evidence Fusion service
- **Replicas:** 3 (stateful, partitioned by `student_id % 3` via Kafka partition assignment — not horizontally scaled arbitrarily, since evidence state must stay co-located for a given student).
- **State store:** local RocksDB per replica, checkpointed to S3 every 60s (Kafka Streams-style state store pattern) — a pod restart replays from the last checkpoint plus Kafka offset, not from zero.
- **Config dependency:** polls the config service every 10s for the live `accept_threshold`; the relaxation ladder is derived from that value on every evaluation, never cached beyond the poll interval.

### Event Ingestion & Dedup (Kafka consumer group)
- **Replicas:** 6, one per Kafka partition on `attendance_events`.
- **Idempotency:** `ON CONFLICT (event_hash) DO UPDATE` at the database, so even a full consumer-group rebalance replaying messages can't double-count.
- **Dead-letter handling:** a message that fails processing 3 times (malformed signature, unknown student_id) goes to `attendance_events.dlq` for manual review, not dropped and not retried forever.

---

## 6. Failure handling and resilience, end to end

| Failure | Detection | Response |
|---|---|---|
| Camera/site network drop | Media gateway heartbeat timeout (15s) | Site relay buffers locally (ring buffer, last 5 min) and replays on reconnect; alert fires at 30s of silence. |
| Kafka partition unavailable | Consumer lag alert | Producers retry with exponential backoff (max 30s), buffering in the site relay if the outage outlasts the local buffer window — this is the one place a genuine multi-hour cloud outage degrades to "no new attendance recorded until reconnect," which is disclosed, not hidden. |
| GPU pool saturated | Queue-depth metric > threshold for 60s | HPA scales out; if at max replicas, frames older than `max_frame_age` (2s at cloud scale, generous vs. the original 0.5s edge budget since there's no single-thread bottleneck anymore) are dropped with a `frame_dropped_backpressure` metric, not silently. |
| Postgres primary failure | RDS Multi-AZ automated failover | ~60-120s failover to standby; application retries with connection-pool-aware backoff (PgBouncer in front of RDS). |
| Region-level outage | Health-check failure across the region | Manual promotion of the warm-standby region (not automatic — a cross-region failover has data-consistency implications worth a human decision, specifically around any attendance events not yet replicated). RPO target 5 minutes (replication lag), RTO target 30 minutes (promotion + DNS cutover). |
| Model serving pod crash | Kubernetes liveness probe | Pod restarts; Triton model repository is read from S3 on startup, so no model artifact is baked into the image and stale. |
| Identity Evidence Fusion pod crash | Kubernetes liveness probe | Restart + RocksDB checkpoint replay from S3 + Kafka offset replay — bounded data loss window equal to the checkpoint interval (60s), not full state loss. |

---

## 7. Why pgvector at this scale, with the actual numbers

15,000 students × 3 sub-centers × 4 models ≈ **180,000 vectors** at steady state, growing linearly with enrollment, not multiplicatively with attendance events (attendance events are relational rows, not new vectors). This is comfortably inside the range where a dedicated vector database earns nothing: pgvector on Postgres is the boring, correct choice for corpora up to the low millions, and a second database system here would mean a second thing to back up, secure, monitor, and keep consistent with the relational student/section data it has to be joined against on every search. Re-evaluate this decision specifically if enrollment scale grows 50-100x (e.g., a multi-institution deployment) — that's the point at which Milvus's distributed architecture starts paying for its operational cost, not before.

---

## 8. Enrollment-side training pipeline (for the LVFace-class backbone)

This is the one part of the system that looks like an ML training pipeline rather than a serving pipeline, so it's specified separately:

1. **Trigger:** manual, or scheduled quarterly — not continuous training, since face-identity backbones don't need retraining as often as the evidence-fusion thresholds might.
2. **Data:** the real-frame-selected enrollment images (§ Layer 4 of the end-to-end flow), held-out validation split by student (not by image, to avoid leakage — the same student's frames must not appear in both train and validation).
3. **Compute:** `gpu-training` node pool, scaled up for the job duration only (hours, not a standing service).
4. **Evaluation gate:** the held-out validation set's TAR@FAR curve must beat the currently-deployed model's curve on the same set before a canary rollout is even offered — this is the enforcement mechanism for the "no benchmark table without a benchmark" principle from the design review.
5. **Rollout:** canary to 5% of recognition traffic (one section, practically) for 48 hours, compare live confidence-score distributions against the control group, then full rollout or rollback via Argo CD.

---

## 9. Deployment and change management

- **GitOps:** every change to Kubernetes manifests, Triton model configs, or service code goes through a PR, CI (test + build + push image), then Argo CD syncs the cluster to match the merged git state. No `kubectl apply` from a laptop, ever — this is what makes "a bad deploy fails a health check instead of taking down the worker" (from the earlier review) actually true rather than a hope.
- **Rollout strategy:** rolling update, `maxUnavailable: 0`, `maxSurge: 25%` for stateless services; the stateful Evidence Fusion service uses a `StatefulSet` with `OnDelete` update strategy so pods are cycled deliberately, one at a time, with checkpoint verification between each.
- **Migration safety:** Postgres schema migrations (Alembic) run as a Kubernetes `Job` before the new application version's pods start accepting traffic, gated by the job's success — a broken migration blocks the deploy instead of running against a schema half the fleet doesn't expect yet.

---

## 10. SLOs

| Metric | Target |
|---|---|
| Attendance-event end-to-end latency (camera frame → ledger write) | p95 < 3s |
| Recognition service availability | 99.9% monthly |
| Enrollment processing time (video upload → searchable in pgvector) | p95 < 5 min |
| False-accept rate (wrong student marked present) | < 1 in 100,000 events, validated against the benchmark harness in §8, not assumed |
| Frame drop rate under peak load (class-change periods, ~150 concurrent streams) | < 0.5% |

These are targets to build alerting thresholds against, not marketing numbers — the benchmark harness from §8 is what makes the false-accept-rate target something you can actually check rather than hope.
