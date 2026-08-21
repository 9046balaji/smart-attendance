# SmartClass — Cloud-Native Target Architecture

**Design premise:** cost is not a constraint. Every choice below is made for correctness, accuracy, and scalability first. Where the current edge-constrained system made a compromise for cheap hardware, this document says so explicitly and picks the stronger option instead.

This keeps everything SmartClass already gets right (event-driven sync, section-scoped identity, signed events, temporal evidence fusion) and replaces the parts that were compromises forced by edge hardware limits, plus fixes every concrete bug found in the earlier code audit by construction — not by patching, by designing them out.

---

## 0. One-paragraph summary

Cameras stream continuously to a cloud ingestion layer. GPU-backed detection and recognition services process every camera in parallel (no more single-thread-per-site bottleneck). A managed vector database replaces the hand-rolled FAISS-file-plus-global-lock system. A message bus decouples every stage so any one component can scale, fail, or redeploy independently. A dedicated identity-fusion service still requires multi-frame corroboration before anything is written to the attendance ledger — the one design decision from the original system that was already correct and stays untouched.

---

## 1. Layer-by-layer architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 1 — CAMERA / SITE EDGE (thin)                                     │
│  RTSP/ONVIF cameras → lightweight local relay (no inference)            │
└───────────────────────────────┬───────────────────────────────────────┘
                                 │ RTSP/SRT over WireGuard tunnel or VPN
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 2 — CLOUD INGESTION                                                │
│  Media gateway (MediaMTX / Kinesis Video Streams) → per-camera frame    │
│  sampler → frame bus (Kafka topic: raw_frames, keyed by camera_id)      │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 3 — DETECTION & TRACKING (GPU autoscaled pool)                    │
│  SCRFD (or upgraded RetinaFace/YOLOv8-Face) detector workers            │
│  BoT-SORT-ReID per-camera track state (Redis-backed, not in-process)    │
│  Output → topic: tracked_faces                                         │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 4 — QUALITY & LIVENESS GATE (GPU autoscaled pool)                 │
│  Face quality scoring (blur, pose, IPD) + real PAD model (MiniFASNet   │
│  or better — depth/texture based, not motion-variance-only)            │
│  Output → topic: verified_faces                                        │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 5 — RECOGNITION ENSEMBLE (GPU autoscaled pool, batched)           │
│  AdaFace + ArcFace + MobileFaceNet, batched across ALL cameras          │
│  (not per-camera sequential) — one aligned record per (image, model)   │
│  pair, keyed explicitly, so no array can silently desync from its IDs  │
│  Output → topic: embeddings                                            │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 6 — IDENTITY VECTOR SEARCH (managed vector DB, sharded)           │
│  PostgreSQL + pgvector, ONE NAMESPACE/PARTITION PER SECTION            │
│  (keeps the section-isolation idea; removes the hand-rolled global     │
│  lock entirely — the DB handles concurrent read/write natively)        │
│  Output → topic: candidate_matches                                     │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 7 — IDENTITY EVIDENCE FUSION (stateful service)                   │
│  Same multi-frame corroboration logic as today (this part was already  │
│  correct) — but thresholds pulled from a live config service, not      │
│  hardcoded constants, and evidence scoped per-track-lineage so         │
│  unrelated tracks can't pool weak matches toward one student           │
│  Output → topic: attendance_events                                     │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 8 — EVENT INGESTION & DEDUPLICATION (backend)                     │
│  Kafka consumer group → SHA-256 event-hash dedup → attendance ledger   │
│  (same idempotency approach as today, now horizontally scaled          │
│  consumers instead of one redis_consumer.py process)                   │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 9 — BUSINESS LOGIC / ORCHESTRATION BACKEND (FastAPI, stateless)   │
│  R22 attendance policy engine, OD/eligibility calculators, timetable   │
│  service, enrollment service — all stateless, horizontally scaled     │
│  behind a load balancer                                                │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 10 — PERSISTENCE                                                  │
│  Managed PostgreSQL (primary + read replicas), managed object storage │
│  for face-crop archives and model artifacts, managed Redis for cache  │
│  and pub/sub, managed KMS for all encryption keys                     │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 11 — API / PRESENTATION                                           │
│  Staff/admin web app, student portal, mobile app — all talk only to    │
│  Layer 9 through an API gateway (auth, rate limiting, WAF)             │
└─────────────────────────────────────────────────────────────────────────┘

  Cross-cutting: SECURITY, OBSERVABILITY, CI/CD — layers 12–14 below.
```

---

## 2. Layer details

### Layer 1 — Camera / Site Edge
Cameras stay dumb on purpose. No inference runs on-site anymore — the site only needs a small relay box (or a cloud-managed camera bridge if the cameras support direct cloud upload) forwarding RTSP/SRT streams over an encrypted tunnel. This removes the entire "edge hardware is the bottleneck" problem class that drove several of the original system's compromises (single-threaded pipeline, small on-device models, INT8 quantization pressure). If a site has poor uplink, this is the one place a cost/latency trade-off still matters — see §5.

### Layer 2 — Cloud Ingestion
A media gateway (MediaMTX, or a managed service like AWS Kinesis Video Streams / GCP's Live Stream API) terminates the camera feeds and publishes sampled frames onto a Kafka topic, partitioned by `camera_id` so downstream consumers can scale per-camera-group without cross-talk. This replaces the original single shared in-process frame queue — Kafka partitions give you the "each camera's frames don't block each other" property the original architecture was missing, for free.

### Layer 3 — Detection & Tracking
GPU worker pool (Kubernetes Deployment + Horizontal Pod Autoscaler on GPU utilization) runs SCRFD (still a well-justified choice — it leads accuracy among efficient/edge-tier detectors on WiderFace; RetinaFace only wins if you want the last percentage point of accuracy at meaningfully higher compute cost, which is a legitimate option now that budget isn't capped).

**Tracker: BoT-SORT-ReID instead of plain ByteTrack.** This is a deliberate change from the original edge design. Pure motion-based trackers (ByteTrack, OC-SORT) are the right choice when brief identity switches are tolerable, but classroom scenes involve exactly the failure mode they're weak on — students turning their heads, briefly occluding each other, leaning across desks. Industry guidance on this is direct: if identity must persist through five or more seconds of occlusion, appearance-based trackers become necessary, and BoT-SORT-ReID has become the practical default for that requirement. ByteTrack's advantage was cost (no per-frame appearance embedding) — irrelevant once GPU budget isn't rationed. BoT-SORT-ReID's track state moves out of in-process memory into Redis, so a detector pod can crash and restart without losing track continuity, and multiple pods can share tracking work for the same camera if needed.

### Layer 4 — Quality & Liveness Gate
This is the one layer the original *edge* pipeline under-invested in relative to its own enrollment pipeline: the enrollment side already has a proper MiniFASNet-based presentation-attack-detection model, but the runtime attendance pipeline only checks bounding-box motion variance. In the cloud version, run the same real PAD model at runtime — GPU budget is no longer the reason to skip it.

### Layer 5 — Recognition Ensemble
Same three-model ensemble (AdaFace, ArcFace, MobileFaceNet) — that choice was correct and stays. Two changes from the current implementation:
1. **Batch across cameras, not within one camera's frame.** A GPU batch of 64 faces from 10 different cameras is far more efficient than 10 sequential single-camera batches of ~6.
2. **Fix the alignment bug by construction.** Every embedding is produced as `(student_id_or_track_id, model_name, vector)` tuples from the start — there's no separate "ID list" that can desync from a "vector list," because there's no separate list at all. This is the design-level fix for the ensemble misattribution bug found in the current code (`ensemble.py`'s `sids` list built with different conditions than the per-model embedding arrays).

### Layer 6 — Identity Vector Search
Replace the hand-rolled FAISS-file-on-disk-plus-global-`threading.Lock()` design with **PostgreSQL + pgvector**, not a separate vector-database service. This is a deliberate, specific pick, not a "pick any of these three" hedge: your total student population and per-section counts are nowhere near the scale (tens of millions of vectors) where a dedicated engine like Qdrant or Milvus earns its operational overhead — for corpora in the hundreds of thousands to low millions, pgvector on Postgres is the boring, correct choice, and you already run Postgres for every other part of this system (student records, sections, timetable, attendance ledger). Keeping vectors in the same database as that relational data means identity search and section/roster lookups happen in the same transaction, with no second system to keep in sync, back up, or secure separately. Keep the section-scoping idea — it's still correct that a classroom search shouldn't scan the whole college — but implement it as one **partition/namespace per section** within the same pgvector table, which gives you:
- Concurrent reads and writes without a hand-written lock (the database handles this correctly, which the original `_faiss_lock` did not — it was global across *all* sections, not per-section as intended).
- Built-in replication and backup, instead of a single `.bin` file on a single disk.
- Room to grow into approximate search (HNSW/IVF) later if section sizes ever grow past where exact FlatIP search stays cheap — not needed today, but the migration path exists without a rewrite.

### Layer 7 — Identity Evidence Fusion
This is the one component of the original system that was already well-designed — multi-frame corroboration before accepting an identity is the right call, and it stays. Two fixes:
1. **Thresholds come from a config service (e.g., a small internal API backed by Postgres, cached in Redis), not hardcoded constants.** The current code hardcodes a `0.65 → 0.52` ladder independent of the actual configured single-frame threshold, so changing one doesn't move the other. In the cloud design, the fusion service reads the live threshold and derives its relaxation ladder from it every time, so they can never drift apart.
2. **Evidence is scoped to a track lineage, not just a raw `student_id` key.** The current design lets two unrelated tracks that both weakly resemble the same student pool their scores together. In the cloud design, evidence only aggregates across frames that a tracking-continuity check confirms belong to the same physical track (accounting for brief occlusion-based track ID changes via a re-linking step), not across arbitrary tracks that happen to both weakly match the same identity.

### Layer 8 — Event Ingestion & Deduplication
Same SHA-256 event-hash idempotency approach as today (`device_id ∥ room_id ∥ student_id ∥ session_id ∥ camera_id ∥ timestamp`) — this was already correct. The only change is operational: this is now a horizontally-scaled Kafka consumer group instead of a single `redis_consumer.py` process, so a burst of events (start-of-day rush across many classrooms) doesn't queue up behind one worker. This also structurally eliminates the "worker container has the wrong module path and crashes on startup" class of bug — with multiple consumer replicas managed by Kubernetes, a bad deploy fails a health check and never receives traffic, instead of silently being the *only* worker and taking the whole pipeline down with it.

### Layer 9 — Business Logic / Orchestration Backend
The existing FastAPI backend's actual logic (R22 attendance policy, OD/eligibility, timetable, enrollment) is sound and ports over largely as-is — it just runs as multiple stateless replicas behind a load balancer instead of a single process, since there's no in-process state left to worry about (sessions, locks, and caches all move to Redis/Postgres in this design).

### Layer 10 — Persistence
- **PostgreSQL**: managed (RDS/Cloud SQL/etc.), with read replicas for reporting queries so heavy attendance-report generation doesn't compete with live write traffic.
- **Object storage** (S3/GCS): face-crop archives, model artifacts, and FAISS/vector-DB snapshots for backup — versioned, so a bad enrollment batch can be rolled back.
- **Redis**: cache + pub/sub + track-state store (Layer 3) + config cache (Layer 7).
- **KMS**: all encryption keys (FAISS/vector-DB-at-rest, JWT signing keys, event-signing HMAC keys) come from a managed key management service, not files or environment variables. This directly fixes the "plaintext FAISS artifacts kept next to the encrypted ones" issue from the current system — with KMS-managed encryption-at-rest on the storage layer itself, there's no plaintext copy to forget to delete, because the storage layer encrypts everything by default.

### Layer 11 — API / Presentation
Staff/admin app, student portal, and mobile app all go through a single API gateway that handles auth, rate limiting, and a WAF. This is also where the student-portal authentication gets fixed properly: replace the DOB-as-password scheme with either OTP-based login (email/SMS) or a real password set at enrollment time, enforced at the gateway with proper rate limiting applied uniformly to every login endpoint — not bolted on per-route like today, where staff login is rate-limited and student login isn't.

---

## 3. Cross-cutting layers

### Layer 12 — Security
- **Transport:** mTLS between every internal service; WireGuard/VPN tunnel from site relays to cloud ingestion.
- **AuthN/AuthZ:** JWT access/refresh tokens for staff (as today), OTP or real passwords for students (fixed, see Layer 11), with the refresh-token blacklist actually checked on every refresh (the current system blacklists on rotation but never checks the blacklist on incoming refresh requests — fixed here by making the token-revocation check a shared middleware every service uses, not something each endpoint has to remember to call).
- **Secrets:** all in a managed secrets manager (AWS Secrets Manager / GCP Secret Manager / Vault), never in config files or environment variables checked into a repo.
- **Encryption at rest:** KMS-backed by default for every data store (Layer 10).
- **Audit:** every write to the attendance ledger, every enrollment change, and every auth event logged to an append-only audit store, separate from the operational database so it can't be altered by the same credentials that write application data.

### Layer 13 — Observability
- **Metrics:** Prometheus + Grafana — per-layer throughput, queue depth, GPU utilization, FAISS/vector-DB query latency, frame-drop rate per camera.
- **Logging:** centralized structured logging (ELK/OpenSearch or a managed equivalent), correlated by a trace ID that follows a frame from ingestion through to attendance-ledger write.
- **Tracing:** OpenTelemetry across all services, so a slow attendance event can be traced back to exactly which layer added the latency.
- **Alerting:** on frame-drop rate, consumer lag, GPU pool saturation, and — importantly — on drift between the fusion-engine's live threshold and the recognition ensemble's configured threshold (making the drift bug from the current system something the monitoring stack would catch automatically, if it ever crept back in).

### Layer 14 — CI/CD & Model Management
- Every service is an independently deployable container; Kubernetes handles rolling deploys with health checks (so a broken worker, like the current `app.redis_consumer` module-path bug, fails a readiness probe and never takes traffic, instead of crash-looping in production).
- A model registry (MLflow or a simple versioned object-storage layout) tracks which model version each recognition worker is running, so a quantized or retrained model can be rolled out to a canary percentage of traffic first, with accuracy metrics compared before a full rollout — directly addressing the "recalibrate thresholds after quantization" concern from the earlier model review.

---

## 4. What stays exactly the same (already correct)

- **Section-scoped identity search** — the idea of never searching outside a student's own section.
- **Signed events** (HMAC) from ingestion through to the ledger.
- **SHA-256 event-hash idempotent deduplication.**
- **Multi-frame identity evidence fusion before writing an attendance record** — single-frame decisions were never trusted, and that discipline carries forward unchanged.
- **The three-model recognition ensemble** (AdaFace + ArcFace + MobileFaceNet) as a concept — only the plumbing around it changes.

## 5. Where cost/latency trade-offs still exist even without a budget ceiling

Removing cost as a constraint doesn't remove physics:
- **Uplink bandwidth at each site** is still a real constraint if a site's internet connection can't sustain continuous multi-camera streaming — this is the one place a local pre-filter (e.g., only stream when motion is detected) may still be worth keeping even in a cloud-first design, purely for latency, not cost.
- **End-to-end latency** (camera → cloud → back) will be higher than pure on-device inference, typically by 100–500ms depending on region and network path. For attendance marking (not a real-time security application), this is well within acceptable bounds, but worth stating explicitly since it's a genuine trade-off, not a free upgrade.
