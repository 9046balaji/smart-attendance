# 01 — System Architecture

**SmartClass EAP (Enrollment Augmentation Pipeline)**

> Scope of this document: the component map, the two-tier Hub/Edge split, the
> deployment topology under Docker Compose, the module layout, and the
> trust/authority model. Pipeline internals live in
> [`02-enrollment-pipeline.md`](02-enrollment-pipeline.md); augmentation tiers in
> [`03-augmentation.md`](03-augmentation.md); embeddings and FAISS in
> [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md).

---

## 1. What the system is

EAP turns **one ID portrait per student** into a **deployable face-recognition
index for a classroom edge node**. Between those two endpoints it:

1. detects, quality-gates and aligns the face (`pipeline/preprocessor.py`,
   `utils/quality_checks.py`);
2. synthesises ~45 identity-preserving variants across two augmentation tiers
   (`pipeline/tier1_classical.py`, `pipeline/tier2_pose.py`);
3. embeds every variant and rejects any whose cosine similarity to the source
   embedding falls below `identity_check_threshold`
   (`pipeline/identity_validator.py`);
4. persists **every accepted variant embedding** as its own row in the Hub
   PostgreSQL database (`hub/database_manager.py`, `hub/models.py`);
5. clusters each student's variants into **k = 3 spherical-k-means sub-centers**
   (`pipeline/spherical_kmeans.py`) and compiles a FAISS bundle
   (`edge/edge_compiler.py`) that edge nodes fetch over HTTP
   (`edge/api_server.py`).

Verified reference cohort (see [`09-performance.md`](09-performance.md)):

| Metric | Value |
| --- | --- |
| Students in manifest | 360 |
| Enrolled | 337 |
| Failed face detection | 23 |
| Other failures | 0 |
| Wall clock | 6 m 10 s (NVIDIA RTX 4050 Laptop, 6 GB) |
| Throughput | 0.93 students/sec |
| Accepted variants/student | 44.7 |
| Variant accept rate | 98.6 % |
| Compiled bundle | 337 students x 3 sub-centers = **1011 vectors** |
| Rank-1 self-recognition | 337/337 = 100.00 % (mean top-1 cosine 0.9449, min 0.8995) |

---

## 2. Component map

```mermaid
graph TD
  OP[Operator CLI] --> ENR[enrollment]
  ENR --> DB[("hub-db<br/>PG16 + pgvector")]
  ENR --> MC[model-cache]
  ENR --> VOL[[faiss-bundles volume]]
  DB --> EC[edge_compiler]
  EC --> VOL
  VOL --> API[edge-api :8000]
  VOL --> MON[monitoring :8001]
  API --> NODE1[Edge node room 101]
  API --> NODE2[Edge node room 102]
```

| Service | Compose name | Image | Port (localhost-bound) | Lifecycle | Purpose |
| --- | --- | --- | --- | --- | --- |
| Hub database | `hub-db` | `smartclass/eap-hub-db` | `127.0.0.1:5432` | `restart: unless-stopped` | PostgreSQL 16 + pgvector. **Source of truth** for students, hierarchy, and every variant embedding. |
| Model cache | `model-cache` | `smartclass/eap-model-cache` | `127.0.0.1:7000` | `restart: unless-stopped` | Serves model files from the `model-cache` volume. Holds a GPU reservation. |
| Edge bundle server | `edge-api` | `smartclass/eap-edge-server` | `127.0.0.1:8000` | `restart: unless-stopped` | FastAPI read-only bundle distribution to classroom nodes. |
| Monitoring dashboard | `monitoring` | `smartclass/eap-monitoring` | `127.0.0.1:8001` | `restart: unless-stopped` | Reads `faiss-bundles` **read-only** and the audit JSONL; renders enrollment/health dashboards. |
| Enrollment service | `enrollment` | `smartclass/eap-enrollment` | — | `restart: "no"` (batch job) | Runs `enroll.py`. The only GPU-heavy component. Writes to Hub DB and the bundle volume. |

All five sit on the `smartclass-network` bridge network. Every published port is
bound to `127.0.0.1`, so nothing is reachable off-host without an explicit
reverse proxy — see
[`10-security-and-compliance.md`](10-security-and-compliance.md).

### 2.1 Dependency order

`docker-compose.yml` encodes startup ordering with health-gated `depends_on`:

```mermaid
graph LR
  DB[hub-db] --> API[edge-api]
  MC[model-cache] --> API
  API --> MON[monitoring]
  DB --> ENR[enrollment]
  MC --> ENR
```

Every long-running service declares a `healthcheck` (`pg_isready` for `hub-db`,
`curl -f /health` for the three HTTP services), and dependants use
`condition: service_healthy`. The `edge-api` `/health` handler in
`edge/api_server.py` deliberately performs **no disk I/O** — a slow bundle
volume must not restart a healthy server. Readiness including bundle inventory
is a separate endpoint, `/api/v1/status`.

---

## 3. The two-tier Hub / Edge split

This is the single most important architectural decision in the system.

```mermaid
graph TD
  subgraph HUB[Hub tier - central, stateful, GPU]
    P[One portrait] --> A[~45 variants]
    A --> E[~45 embeddings]
    E --> R[("face_embedding rows<br/>one row per variant")]
  end
  subgraph EDGE[Edge tier - classroom, read-only]
    R --> K[spherical k-means k=3]
    K --> IDX[faiss_index.bin<br/>3 vectors/student]
    IDX --> MATCH[max-sim over sub-centers]
  end
```

**Hub keeps everything; Edge gets a compiled projection.**

| Concern | Hub tier | Edge tier |
| --- | --- | --- |
| Storage granularity | one `face_embedding` row per accepted variant | 3 sub-center vectors per student |
| Mutability | full CRUD, temporal sessions, soft delete, drift healing | immutable artifact, replaced wholesale |
| Compute | GPU inference, augmentation, clustering | ANN search only |
| Failure blast radius | recoverable; recompile | stale bundle until next push |

**Why the split exists:**

1. **Recompilation must be lossless.** Because the Hub retains every variant
   embedding rather than a collapsed centroid (see the `FaceEmbedding` docstring
   in `hub/models.py`: *"EmbeddingAggregator used to centroid-merge; the Hub
   keeps every variant"*), changing `k`, the aggregation mode, or the index type
   is a pure recompile — no re-photographing, no re-inference, no GPU.
2. **Edge nodes must be cheap and stateless.** A classroom node needs a 512-dim
   HNSW index and a JSON map, not PostgreSQL and not an augmentation stack.
3. **Sub-centers restore pose coverage that a centroid destroys.** A single
   averaged vector per student collapses yaw variance; a profile probe then
   fails against it. Three clusters (frontal / left profile / right profile, per
   the `sub_center` block in `config/eap_config.yaml`) let the edge take
   `max(sim(probe, sub_i))`. `student_map.json` carries `sub_center_count` so a
   node knows a top-1 hit is *one pose cluster of an identity*, not the identity.
4. **Scoping is a Hub query, not an edge concern.** Bundles are compiled per
   hierarchy path — `2026/CSE/A`, `2026/CSE`, `2026`, or `ALL` — resolved by
   `DatabaseManager.get_students_in_subtree()`. Room 101 downloads only its own
   section, which bounds both index size and PII exposure.

---

## 4. Data flow: photo to deployed bundle

```mermaid
flowchart TD
  CSV[students.csv manifest] --> LOAD[safe_imread + compute_image_hash]
  LOAD --> PRE[FacePreprocessor.preprocess<br/>SCRFD detect, quality gates, align]
  PRE --> SRC[source embedding]
  PRE --> T1[Tier1Augmentor.augment]
  PRE --> T2[Tier2PoseSynthesizer.augment]
  T1 --> CAND[candidate variant list]
  T2 --> CAND
  SRC --> CAND
  CAND --> GPU[get_embeddings_batch<br/>one GPU pass per chunk]
  GPU --> GATE{cosine >= 0.48}
  GATE -->|no| REJ[rejected]
  GATE -->|yes| ACC[accepted_embs]
  ACC --> AGG[sub-center aggregator<br/>working bundle]
  ACC --> DBW[DatabaseManager.enroll_student]
  DBW --> HUB[("face_embedding rows")]
  HUB --> COMP[compile_edge_bundle]
  COMP --> KM[spherical_kmeans k=3]
  KM --> OUT[faiss_index.bin<br/>student_map.json<br/>bundle_manifest.json]
  OUT --> SRV[edge-api GET bundles]
  SRV --> NODE[classroom edge node]
```

Two things about this diagram are easy to get wrong:

- **The working bundle written by `enroll_batch` is not the deployable bundle.**
  `EnrollmentOrchestrator` feeds accepted embeddings to the in-run aggregator
  *and* to the Hub. The artifact an edge node consumes is produced later, by
  `compile_edge_bundle()` reading the **database**. See §7.
- **Identity gating is two-model when available.** `_enroll_chunk` accepts a
  variant only if the primary cosine clears `self.validator.threshold` **and**,
  when `CVLFaceValidator.is_available()`, the CVLFace cosine clears
  `cvlface.threshold`. In the reference run CVLFace is unavailable
  (`cvlface.required: false`), so a single-model gate was in force — recorded in
  the bundle's provenance block. Details in
  [`06-quality-and-validation.md`](06-quality-and-validation.md).

### 4.1 Bundle artifacts

`compile_edge_bundle()` writes exactly three files per target:

| File | Content |
| --- | --- |
| `faiss_index.bin` | `IndexHNSWFlat`, dim 512, `METRIC_INNER_PRODUCT`, M=32, efConstruction=200, efSearch=64 |
| `student_map.json` | schema v2: `embedding_indices` list per student, `embedding_idx` for v1 compat, `sessions[]`, `sub_center_count`, `aggregation_mode` |
| `bundle_manifest.json` | SHA-256 of the other two files, counts, and the `index` block (type / metric / dim / HNSW params) |

The manifest records `resolved_index_type` — *what was actually built*, returned
by `_build_index()` — not what was requested. An edge node that cannot tell
`IndexHNSWFlat` from `IndexFlatIP` has no basis for setting `efSearch`.

---

## 5. Sequence of a full enrollment run

```mermaid
sequenceDiagram
  participant OP as Operator
  participant EN as enroll.py
  participant OR as Orchestrator
  participant GPU as IdentityValidator
  participant DB as Hub DB
  participant EC as edge_compiler
  participant API as edge-api

  OP->>EN: enroll.py --input --output --gpu --compile-edge --target
  EN->>EN: load_config + argparse validation
  EN->>OR: EnrollmentOrchestrator(config)
  OR->>DB: connect via DATABASE_URL (dual-write on)
  EN->>OR: validate_stage_activation(allow_degraded)
  OR-->>EN: abort if a requested stage is inactive
  loop per chunk of batch_chunk_size students
    OR->>OR: preprocess_quality (CPU)
    OR->>OR: tier1_augment + tier2_augment (CPU)
    OR->>GPU: get_embeddings_batch(all chunk variants)
    GPU-->>OR: embeddings
    OR->>OR: cosine gate vs source (>= 0.48)
    OR->>OR: subcenter_aggregate
    OR->>DB: enroll_student(embedding=accepted_embs)
    OR->>OR: checkpoint every 10 students
  end
  OR->>OR: telemetry_profile.json + enrollment_report.html
  OR->>OR: save_bundle(extra_manifest=build_provenance())
  EN->>EC: compile_edge_bundle(target, edge_out, db)
  EC->>DB: get_students_in_subtree + get_active_embedding_rows_for_target
  EC->>EC: spherical_kmeans(k=3) then IndexHNSWFlat
  EC-->>OP: faiss_index.bin, student_map.json, bundle_manifest.json
  API-->>API: serves the bundle volume read-only
```

Note the ordering guarantee inside the compiler: rows arrive from
`get_active_embedding_rows_for_target()` ordered by
`(student_id, session_version, id)`, and the seeded k-means init is
order-dependent. Reordering rows in the compiler would silently produce
different vectors than enrollment did — the code comments call this out
explicitly.

### 5.1 Where the wall clock goes

| Stage (profiler label) | Share of wall clock |
| --- | --- |
| `gpu_batch_validate` | 87.8 % |
| `preprocess_quality` | 4.4 % |
| `hub_db_write` | 2.5 % |
| `tier2_augment` | 0.9 % |
| `tier1_augment` | 0.5 % |
| `subcenter_aggregate` | 0.1 % |

Embedding inference dominates. The reason is in the config comment on
`embedding.backend`: the backend key selects a backend **class**, while the
weights come from `models.recognizer`, currently `w600k_r50.onnx` — a ResNet-50,
166 MB — *not* MobileFaceNet despite the string `"mobilefacenet"`. That is an
accuracy-first choice that is defensible for offline enrollment, but it is the
single largest lever for a speedup. See [`09-performance.md`](09-performance.md).

---

## 6. Deployment topology

```mermaid
graph TD
  subgraph HOST[Docker host with NVIDIA GPU]
    subgraph NET[smartclass-network bridge]
      DB[("hub-db")]
      MC[model-cache GPU]
      API[edge-api]
      MON[monitoring]
      ENR[enrollment GPU batch]
    end
    V1[[hub-db-data]] --- DB
    V2[[model-cache]] --- MC
    V3[[faiss-bundles]] --- ENR
    V3 --- API
    V3 --- MON
  end
  API --> LAN[classroom edge nodes]
```

### 6.1 Volumes and who writes them

| Volume | Writer | Readers |
| --- | --- | --- |
| `hub-db-data`, `hub-db-logs` | `hub-db` | — |
| `model-cache` | `model-cache` | `model-cache` |
| `faiss-bundles` | `enrollment` (read-write) | `edge-api` (`:ro`), `monitoring` (`:ro` at `/data/metrics`) |
| `edge-bundle-cache` | `edge-api` | `edge-api` |
| `enrollment-logs`, `monitoring-logs` | respective service | — |

`faiss-bundles` is the hand-off surface, and it is **written by exactly one
service**: only `enrollment` mounts it read-write. Distribution and monitoring
both mount it read-only. That mount configuration is what makes the authority
model in §7 enforceable rather than merely conventional.

The `enrollment` service also bind-mounts the working tree (`./pipeline`,
`./utils`, `./hub`, `./edge`, `./config`, `./models`, plus the entry scripts) at
`:ro`, so a run executes the checked-out code rather than whatever was baked in
at image build. The compose file records why `./edge` was added: without it a
`compile_edge` run silently used the image-baked `edge_compiler`, reported the
old aggregation mode, and produced a different bundle than the working tree
specified.

### 6.2 GPU access

GPU is granted through the compose block:

```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: all
          capabilities: [gpu]
```

present on **`enrollment`** and **`model-cache`**. `edge-api` and `monitoring`
have no device reservation — they are pure I/O services.

> **Operational gotcha:** `docker compose run` does **not** accept a `--gpus`
> flag. The reservation block above is the mechanism; do not try to add
> `--gpus all` on the command line. See [`08-operations.md`](08-operations.md).

Resource envelopes (`deploy.resources`): `enrollment` reserves 4 CPU / 8 GB and
is limited to 8 CPU / 16 GB; `hub-db` reserves 2 CPU / 4 GB, limited to 4 CPU /
8 GB, with `shared_buffers=256MB` and `max_connections=200`; `edge-api` 1–2 CPU,
1–2 GB; `monitoring` 0.5–1 CPU, 512 MB–1 GB.

Thread discipline is set in `enroll.py` *before any heavy import*:
`OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS`,
`VECLIB_MAXIMUM_THREADS` and `NUMEXPR_NUM_THREADS` are `setdefault`-ed to `1`,
and `cv2.setNumThreads(1)` is called. ONNX Runtime, OpenCV and BLAS each spawn
their own OpenMP pools; left unpinned they fight for cores under chunk-level
parallelism. The compiler separately calls `faiss.omp_set_num_threads()`.

---

## 7. Trust and authority model

Two invariants. Everything else in this section derives from them.

> **I1 — The Hub database is the single source of truth.**
> **I2 — Only `edge/edge_compiler.py` may produce a deployable bundle.**

```mermaid
graph TD
  ENR[enroll.py] -->|writes rows| DB[("Hub DB")]
  ENR -->|writes working bundle| WB[faiss_bundle<br/>NOT deployable]
  DB -->|sole read path| EC[edge_compiler]
  EC -->|only deployable artifact| BUN[edge bundle]
  BUN --> API[edge-api read-only]
```

**How I2 is enforced in code, not by convention:**

1. **`--mode incremental` refuses to guess.** `enroll.py` hard-errors if the
   operator has not explicitly chosen `--compile-edge` or `--no-compile-edge`.
   An incremental run's own FAISS output contains *only the newly-added
   students*; deploying it would erase recognition for the entire existing
   cohort. The argparse tri-state (`default=None`) exists precisely to
   distinguish "operator opted out" from "operator did not decide".
2. **Partial bundles are stamped twice.** `build_provenance()` sets
   `partial: true`, `deployable: false` and a reason in `bundle_manifest.json`
   for tooling, and `_write_partial_marker()` drops a human-readable warning file
   for the operator who is about to copy the directory to a node.
3. **Degraded runs cannot masquerade as healthy ones.**
   `validate_stage_activation()` aborts the run when a stage the config
   *requested* failed to initialise, unless `--allow-degraded` is passed. The
   failure mode being guarded is silent self-disabling: MediaPipe, CVLFace and
   the compositor each degrade quietly, yielding a bundle that looks healthy but
   was built from a fraction of the intended augmentation set.
   `build_provenance()` stamps `stages`, `degraded_stages`, `fully_activated`,
   the model paths, the thresholds, the seed, and the list of
   `low_variant_enrollments` into every manifest.
4. **`edge-api` cannot mint bundles.** It mounts `faiss-bundles` `:ro` and
   exposes only `GET` routes: `/health`, `/api/v1/status`, `/api/v1/bundles`,
   `.../manifest`, `.../student_map`, `.../index`, `.../verify`. Bundle ids are
   matched against `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$` before touching the
   filesystem, so no separator or dot-segment reaches a path join.
5. **Integrity is checkable end to end.** The compiler writes SHA-256 per file;
   `/api/v1/bundles/{id}/index` echoes it in an `X-Bundle-Checksum` header;
   `/api/v1/bundles/{id}/verify` re-hashes server-side and reports per-file
   `ok` / `checksum_mismatch` / `missing` / `unreadable`.

**On `min_valid_variants`:** it is an *alert*, not a gate. A student with a
single accepted variant is still enrolled, and the k sub-centers are padded from
that one vector. The orchestrator therefore records exactly who into
`low_variant_students`, so a thin enrolment is visible in the bundle rather than
in a log line that scrolls past.

**PII boundary.** `utils/audit_logger.py` writes an append-only JSON-lines trail
with HMAC-pseudonymised student ids and no names, images or raw biometrics.
Because that trail deliberately cannot tell an operator *who* to re-photograph,
every non-enrolled student is also routed to `_ManualReviewQueue` — the
operator-facing CSV. The HMAC key comes from `EAP_AUDIT_PSEUDONYM_KEY`; the
compose file notes that student ids are a small, highly structured space
(e.g. `221FA18101`) and that an unkeyed SHA-256 digest is reversible by
enumeration in seconds. Full treatment in
[`10-security-and-compliance.md`](10-security-and-compliance.md).

---

## 8. Module layout

| Module | Responsibility | Key entry points |
| --- | --- | --- |
| `config/` | YAML load + validation; single tunables file | `config_loader.load_config()`, `eap_config.yaml` |
| `pipeline/` | Everything from image bytes to accepted embeddings | `EnrollmentOrchestrator`, `FacePreprocessor`, `Tier1Augmentor`, `Tier2PoseSynthesizer`, `IdentityValidator`, `spherical_kmeans`, `CheckpointManager`, `PipelineProfiler` |
| `hub/` | Central state: schema, CRUD, hygiene | `DatabaseManager`, `models.py` (`OrganizationNode`, `Student`, `FaceEmbedding`), `drift_healer.py`, `lru_subcenter_pool.py`, `cvlface_validator.py` |
| `edge/` | Bundle production and distribution, plus edge backbones | `compile_edge_bundle()`, `compile_edge_bundles()`, `get_reverse_map()`, `api_server.py`, `ghostfacenet_backbone.py`, `neural_adapter.py` |
| `utils/` | Cross-cutting: audit, quality gates, reports, I/O, migration | `AuditLogger`, `quality_checks.py`, `generate_enrollment_report()`, `safe_imread`, `compute_image_hash`, `bundle_migration.py` |
| `monitoring/` | Metrics aggregation, health, dashboards | `metrics.py`, `health.py`, `aggregator.py`, `alerts.py`, `dashboard.generate_html_dashboard()`, `api_server.py` |

Top-level entry points: `enroll.py` (enrollment CLI, seven `--mode` values),
`compile_edge.py` (standalone Hub-to-bundle compile), `build_manifests.py`,
`validate_photos.py`, `verify_enrollment_rank1.py`, `benchmark_enrollment.py`.

**Layering rule.** `pipeline/` and `edge/` may import `hub/`, `utils/` and
`config/`. `hub/` imports neither `pipeline/` nor `edge/`. `edge_compiler.py`
imports exactly one pipeline symbol — `pipeline.spherical_kmeans` — because the
enrollment aggregator and the compiler **must** run the same clustering
algorithm with the same seed for a recompiled bundle to reproduce the enrolled
vectors.

---

## 9. Key architectural decisions

| # | Decision | Rationale | Where |
| --- | --- | --- | --- |
| D1 | Hub stores every variant embedding, not a centroid | Re-clustering with a different k or aggregation mode becomes a pure recompile; no re-inference | `hub/models.py` `FaceEmbedding` |
| D2 | k = 3 spherical k-means sub-centers per student | Geodesic clustering on the unit sphere preserves yaw variance a centroid destroys; the edge takes max-sim over the 3 | `config/eap_config.yaml` `sub_center`, `pipeline/spherical_kmeans.py` |
| D3 | `IndexHNSWFlat` over `IndexFlatIP` | O(log N) search at edge nodes; the compiler still supports `IndexFlatIP` and `IndexHNSWSQ` (8-bit, documented as ~75 % memory reduction) via `index_type` | `edge/edge_compiler.py::_build_index` |
| D4 | Chunked batch GPU inference (`batch_chunk_size: 4`) | CPU preprocess/augment runs per student, then one large forward pass per chunk. With inference at 87.8 % of wall clock, batching is where the throughput is | `_enroll_chunk` |
| D5 | Seed 42 everywhere (`random_seed`, `sub_center.random_state`, `kmeans_random_state`) | Reproducible bundles; k-means init is seeded *and* order-dependent, so identical inputs must give identical vectors | config + `compile_edge_bundle` args |
| D6 | Identity gate at cosine >= 0.48 | Config documents it as FAR=1e-5 calibrated; an augmentation that drifts off-identity is worse than no augmentation | `pipeline.identity_check_threshold` |
| D7 | Fail-loud stage activation | Silent degradation produces bundles indistinguishable from healthy ones after the fact | `validate_stage_activation()` |
| D8 | Provenance stamped into every manifest | Post-hoc forensics on a bundle: which stages, which models, which thresholds, which seed | `build_provenance()` |
| D9 | `student_map.json` schema v2 with v1 fallback | `embedding_indices` (list) supports multi-session and multi-sub-center; `embedding_idx` (int) keeps older edge nodes working | `edge/edge_compiler.py`, `get_reverse_map()` |
| D10 | `checkpoint_every: 10` | Was 500 and never fired for sub-100-student batches; at 10, a crash at student 69 resumes from 60 | `config/eap_config.yaml` |
| D11 | Soft delete plus `deactivation_reason` | Reactivating a student must restore only what *that student's* deactivation removed — never rows retired as `superseded`, `drift_healed` or `slot_evicted` | `hub/models.py` |
| D12 | Temporal `session_version` | A 6-month or next-year re-photograph adds a session; all sessions stay active so the index covers appearance drift | `FaceEmbedding.session_version` |

---

## 10. Data model summary

Full treatment in [`05-data-model.md`](05-data-model.md); the shape matters here
because it is what makes recompilation cheap.

```mermaid
erDiagram
  ORGANIZATION_NODE ||--o{ ORGANIZATION_NODE : parent_of
  ORGANIZATION_NODE ||--o{ STUDENT : contains
  STUDENT ||--o{ FACE_EMBEDDING : has
```

- `organization_node` — self-referencing `university -> year -> branch ->
  section`. `full_path` (e.g. `2026/CSE/A`) is unique and carries a
  `text_pattern_ops` prefix index, so subtree resolution is an indexed lookup
  rather than a recursive traversal.
- `student` — institution `student_id` (unique, indexed), distinct from the
  internal UUID primary key; `is_active` for soft delete.
- `face_embedding` — one row per accepted variant. `vector` is pgvector
  `Vector(512)` (text fallback for dev without pgvector), plus
  `session_version`, `model_version`, `is_active`, `deactivation_reason`, and
  the LRU pool columns (`slot_type`, `slot_index`, `match_count`,
  `last_matched_at`). Indexed on `(student_id, is_active)`,
  `(student_id, session_version, is_active)` and
  `(student_id, slot_type, is_active)`.

`model_version` exists because embedding spaces are model-specific: embeddings
from different recognizers must never share a FAISS index.

---

## 11. Models in use

| Role | Artifact | Note |
| --- | --- | --- |
| Detection | `models/scrfd_10g_bnkps.onnx` | `detector.mode: "scrfd"`; `retinaface_enrollment` is the alternative |
| Recognition | `models/w600k_r50.onnx` | ResNet-50, 166 MB. `embedding.backend: "mobilefacenet"` names the backend **class**, not these weights |
| Liveness | `models/minifasnet_v2.onnx` | loaded in `pipeline/preprocessor.py`; spoof suspicion raises `SpoofReviewRequiredError`, routing the student to the manual review queue |
| Landmarks | `models/face_landmarker.task` | MediaPipe; used by the quality gates and by Tier-2 pose warping |

Implemented but not active in the reference configuration:
`edge/ghostfacenet_backbone.py` (GhostFaceNetV2, selectable via
`embedding.backend: "ghostfacenet_v2"` once weights are placed at
`models/ghostfacenet_v2_p22.onnx`) and `hub/cvlface_validator.py` (CVLFace
ViT-Base KP-RPE secondary validator).

---

## 12. Stage activation in the reference run

| Stage | State | Reason |
| --- | --- | --- |
| `tier1_classical` | **active** | — |
| `tier2_pose` | **active** | requires MediaPipe FaceLandmarker; `Dockerfile.enrollment` installs `libgles2` for `libGLESv2.so.2`, without which Tier-2 silently produces nothing |
| `quality_guardrail` | **active** | MediaPipe landmark detector present |
| `liveness_minifasnet` | **active** | — |
| `background_compositor` | disabled by config | needs operator-supplied classroom photographs in `assets/classroom_refs/` |
| `restoration` | disabled by config | CodeFormer dependency unresolvable: `codeformer-pytorch` is not on PyPI, and `basicsr` imports `torchvision.transforms.functional_tensor`, removed in torchvision >= 0.17. `models/codeformer.pth` ships; only a working arch import is missing |
| `cvlface_secondary` | disabled by config | weights unavailable (`cvlface.required: false`) |
| `tier2_3ddfa` | disabled by config | `use_3ddfa: false`; `pipeline/tier2_3ddfa.py` is implemented but needs 3DDFA_V2 model files |

A stage that is `requested: true` but `active: false` is a silent capability
loss, and is exactly what `_describe_stage_activation()` and
`validate_stage_activation()` exist to surface. Note the reciprocal hazard the
config comments record: leaving `restoration.enabled` or `compositor.enabled`
`true` in an environment that cannot satisfy them **aborts** enrollment on the
activation gate. See [`06-quality-and-validation.md`](06-quality-and-validation.md).

---

## 13. Verification status

- Test suite: **277 passing, 1 skipped** — see
  [`11-testing-and-verification.md`](11-testing-and-verification.md).
- Rank-1 self-recognition on the compiled bundle: 337/337 = 100.00 %,
  mean top-1 cosine 0.9449, min 0.8995 (`verify_enrollment_rank1.py`).

**Not verified, stated explicitly rather than guessed:**

- Multi-node edge behaviour at scale. Every measurement above comes from a
  single 360-student cohort on one RTX 4050 laptop. No multi-classroom or
  multi-thousand-student figures exist in this repository.
- End-to-end classroom attendance accuracy. The 100 % figure is *self*
  recognition on enrollment-derived probes — an index-integrity check, not a
  field accuracy result.
- HNSW recall versus exact `IndexFlatIP` on this data. The "~10x speedup with
  >99 % recall at 5000+ students" line in `eap_config.yaml` is a design note in
  a comment, not a measurement on this cohort. The same applies to the
  `IndexHNSWSQ` "~75 % memory reduction" figure.
- The FAR=1e-5 calibration behind `identity_check_threshold: 0.48` is asserted
  in the config comment; no calibration run is reproduced in this repository.
- `docker-compose.hybrid.yml`, `helm/` and `deployment/` exist in the tree but
  are outside the scope of this document; the topology described above is the
  `docker-compose.yml` one.
