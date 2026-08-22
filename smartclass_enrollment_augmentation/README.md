# SmartClass EAP — Enrollment Augmentation Pipeline

Turns **one ID portrait per student** into a deployable face-recognition index for classroom attendance.

A single passport-style photograph is not enough to recognise a student sitting three rows back under fluorescent light at a 25° angle. EAP closes that gap: it synthesises ~45 identity-preserving variants of each portrait, verifies every one against the original face, clusters each student into three pose sub-centres, and compiles a FAISS index that classroom edge nodes query.

```mermaid
flowchart LR
    A[ID portrait] --> B[Detect + align<br/>112x112]
    B --> C[Quality &<br/>liveness gates]
    C --> D[Tier-1 + Tier-2<br/>~45 variants]
    D --> E[Embed on GPU<br/>512-d]
    E --> F{Identity filter<br/>cos >= 0.48}
    F -->|accept| G[Spherical k-means<br/>3 sub-centres]
    F -->|reject| H[Discard]
    G --> I[("Hub DB<br/>Postgres + pgvector")]
    I --> J[compile_edge]
    J --> K[FAISS bundle]
    K --> L[Edge nodes]
```

---

## Status

| | |
|---|---|
| Cohort enrolled | **337 / 360** students, 23 queued for manual review |
| Bundle | 1011 vectors — 337 students × 3 sub-centres, `IndexHNSWFlat`, 512-d |
| Rank-1 self-recognition | **100.00%** (337/337), mean top-1 cosine 0.9449 |
| Enrollment throughput | 0.93 students/sec — 6m10s for 360 on an RTX 4050 Laptop |
| Tests | **277 passing**, 1 skipped, ruff clean |
| Pipeline integrity | `degraded_stages: []`, `fully_activated: true` |

> **Read this before trusting the numbers.** The 100% rank-1 figure is a *self-recognition control* — it re-embeds each enrollment portrait and checks it resolves to the right student. It proves the index is sound; it is **not** field accuracy. Measured on real classroom photographs, only **9.4%** of detected faces reach the same 0.48 identity threshold. That gap is a camera problem, not a pipeline problem — see [Known limitations](#known-limitations).

---

## Documentation

| # | Document | What it covers |
|---|---|---|
| 01 | [Architecture](docs/01-architecture.md) | Component map, Hub/Edge split, deployment topology, module responsibilities |
| 02 | [Enrollment pipeline](docs/02-enrollment-pipeline.md) | The ten stages from CSV row to indexed student, failure paths, provenance |
| 03 | [Augmentation](docs/03-augmentation.md) | All 21 Tier-1 variants and Tier-2 pose synthesis, with the mathematics of each transform |
| 04 | [Embeddings & indexing](docs/04-embeddings-and-indexing.md) | ArcFace embeddings, spherical k-means sub-centres, FAISS HNSW, order invariance |
| 05 | [Data model](docs/05-data-model.md) | Postgres schema, temporal versioning, student lifecycle operations |
| 06 | [Quality & validation](docs/06-quality-and-validation.md) | Detection, quality gates, liveness, the identity filter and its thresholds |
| 07 | [Edge deployment](docs/07-edge-deployment.md) | Bundle format, compilation, the bundle server API, edge integration |
| 08 | [Operations](docs/08-operations.md) | CLI reference, Docker, GPU, runbooks, troubleshooting |
| 09 | [Performance](docs/09-performance.md) | Profiling, the 87.8% bottleneck, tuning levers, capacity planning |
| 10 | [Security & compliance](docs/10-security-and-compliance.md) | DPDP obligations, pseudonymisation, threat model, known gaps |
| 11 | [Testing & verification](docs/11-testing-and-verification.md) | Test map, verification methodology, end-to-end evidence |

---

## Quickstart

**Prerequisites:** Docker with the NVIDIA container runtime, an NVIDIA GPU, and model weights in `models/`.

```bash
# 1. Configure — set EAP_AUDIT_PSEUDONYM_KEY to a real secret
cp .env.example .env

# 2. Bring up the always-on services
docker compose up -d hub-db model-cache edge-api monitoring

# 3. Enrol a cohort
docker compose run --rm enrollment enroll.py \
    --input /input/students.csv \
    --output /output/faiss_bundle \
    --gpu

# 4. Compile the deployable edge bundle from the Hub
docker compose run --rm --entrypoint python enrollment \
    compile_edge.py --target ALL --output /output/faiss_bundle/edge_ALL
```

> **GPU note.** GPU access comes from the Compose `deploy.resources.reservations.devices` block. `docker compose run` does **not** accept a `--gpus` flag — passing one fails with `unknown flag: --gpus`.

> **Windows note.** Use PowerShell. Git Bash rewrites container paths like `/input/students.csv` into Windows paths; set `MSYS_NO_PATHCONV=1` if you must use it.

Input CSV requires `student_id`, `photo_path`, `year`, `section`, and one of `branch`/`department`. Optional: `name`, `roll_number`, `dob`, `target_path`.

---

## How it works

### Augmentation proposes, validation disposes

Augmentation is generous — 21 classical transforms plus pose synthesis — but nothing enters the index unverified. Every variant is embedded and compared against the **source** portrait's embedding:

```
accept variant  ⟺  cos(e_variant, e_source) ≥ 0.48
```

Anchoring to the source rather than a running centroid stops drift compounding. On the real cohort **98.6%** of variants pass, giving 44.7 accepted per student.

### Three sub-centres, not one average

Averaging a student's variants into one vector collapses pose: a profile probe gets compared against a frontal-dominated mean and falls below threshold. Instead each student is represented by **k=3 sub-centres** from spherical k-means, and lookup takes the maximum similarity across them.

The clustering is **order-invariant** — initialisation is derived from the vector contents (farthest-point selection), not from row indices. This matters more than it sounds: the Hub returns rows ordered by a `uuid4` primary key, so an index-seeded initialiser produced *different* sub-centres depending on which code path ran, and a database restore reassigning ids would have silently changed the deployed bundle. See [04](docs/04-embeddings-and-indexing.md).

### The Hub is the only source of truth

`compile_edge` is the **only** sanctioned producer of a deployable bundle. Incremental enrollment can only ever hold the students it just processed, so its output is quarantined in `partial_bundle/` behind an `INCOMPLETE_DO_NOT_DEPLOY.txt` marker and `deployable: false` manifest flag — and `--mode incremental` refuses to run unless you explicitly choose `--compile-edge` or `--no-compile-edge`.

Enrollment-built and Hub-recompiled bundles are numerically identical: 337/337 students within `1e-5`, max element difference `7.451e-08`.

### Failures are loud, never silent

Two mechanisms exist because of real incidents:

- **Stage activation gate.** Several stages disable themselves on a caught exception. MediaPipe once failed to load in Docker over a missing `libGLESv2.so.2`, silently switching off Tier-2 *and* the quality guardrail while the run still reported success — variants/student fell from 44.7 to ~21 with no error. `validate_stage_activation()` now aborts unless you pass `--allow-degraded`.
- **Manual review queue.** The audit log pseudonymises student ids for DPDP compliance, so it cannot tell an operator *who* failed. Every non-enrolled student is therefore also written to `manual_review_queue.csv` with an actionable reason.

---

## Repository layout

```
enroll.py                  Main CLI — enrollment and all lifecycle modes
compile_edge.py            Compile a deployable bundle from the Hub
validate_photos.py         Pre-flight source-photo quality report
verify_enrollment_rank1.py Rank-1 control: enrollment quality vs capture quality
evaluate_real_photos_cosine.py  Real-classroom evaluation on true cosine

pipeline/                  Enrollment stages
  orchestrator.py            Batch loop, chunking, provenance, review queue
  preprocessor.py            SCRFD detection, alignment, quality, liveness
  tier1_classical.py         21 photometric/geometric variants
  tier2_pose.py              MediaPipe pose/illumination/occlusion synthesis
  identity_validator.py      Embedding backends and the identity filter
  spherical_kmeans.py        Shared, order-invariant clustering
  embedding_aggregator_v2_subcenter.py  Sub-centre aggregation + bundle write

hub/                       PostgreSQL Hub — the source of truth
  models.py                  ORM schema
  database_manager.py        CRUD, lifecycle, idempotent re-enrollment
  drift_healer.py            DBSCAN outlier removal
  lru_subcenter_pool.py      Adaptive appearance slots (P2-1)

edge/                      Bundle production and distribution
  edge_compiler.py           Hub → FAISS bundle
  api_server.py              Bundle server (list / manifest / index / verify)

utils/                     I/O, audit logging, quality checks, reporting
config/eap_config.yaml     All tunable parameters
docker/                    Dockerfiles per service
tests/                     277 tests
```

---

## Known limitations

**Classroom capture is the binding constraint.** On 20 real classroom photographs (342 detected faces), only 9.4% reached cosine ≥ 0.48. Recognition is almost entirely determined by face pixel size:

| face size | faces | mean cosine | ≥ 0.48 |
|---|---|---|---|
| < 40 px | 150 (44%) | 0.161 | **0%** |
| 40–60 px | 159 (46%) | 0.277 | 6.9% |
| 60–80 px | 30 (9%) | 0.505 | **63.3%** |
| > 120 px | 2 | 0.652 | **100%** |

**90% of detected classroom faces are under 60 px.** Above that threshold recognition works well; below it, no threshold tuning or model change recovers detail that was never captured. Raising the detector's `input_size` was tested (640 → 1600) and gained zero additional ≥60 px faces.

The test photographs were also **WhatsApp-recompressed** — 0.79–1.92 MP, under 2 bits/pixel, EXIF stripped — so the pipeline has never seen the camera's real output. Obtaining originals is free and should be tried before any hardware change.

**Other open items**

- Deleted or moved students remain recognisable at edge nodes until the next recompile and push (HNSW has no in-place deletion). This needs a defined deletion SLA.
- `restoration` is disabled — the documented CodeFormer package name does not exist on PyPI. `codeformer-pip` does work (weights load with 0 missing keys), and `docker/Dockerfile.restoration` is provided, but restoration cannot recover uncaptured detail and should be validated on Δcosine and FAR before use.
- `background_compositor` is disabled pending real classroom reference photographs.
- The CVLFace secondary validator is disabled — weights unavailable.
- The org hierarchy instantiates only `section` nodes, and `"3"` denotes year-of-study, so paths collide across intake cohorts.

---

## Configuration

All parameters live in [`config/eap_config.yaml`](config/eap_config.yaml). The ones that matter most:

| Key | Value | Effect |
|---|---|---|
| `pipeline.identity_check_threshold` | 0.48 | Variant accept/reject floor |
| `pipeline.batch_chunk_size` | 4 | Students per GPU batch |
| `pipeline.random_seed` | 42 | Reproducibility |
| `pipeline.min_valid_variants` | 10 | Alert-only; does not block enrollment |
| `models.recognizer` | `w600k_r50.onnx` | ResNet-50 — note `embedding.backend` names the *class*, not these weights |
| `subcenter.k_sub_centers` | 3 | Sub-centres per student |

---

## Contributing

```bash
python -m pytest tests/ -q      # 277 passing
python -m ruff check .          # must be clean
```

Source directories `pipeline/`, `utils/`, `hub/`, `edge/` and `tests/` are bind-mounted into the enrollment container, so changes take effect on the next `docker compose run`. Anything outside them requires an image rebuild.

Conventions: comments explain *why* — especially the failure a line prevents; type hints and Google-style docstrings throughout; a regression test accompanies every bug fix, and it must pin the property that actually broke rather than the code path that happened to be convenient. See [11](docs/11-testing-and-verification.md) for worked examples of tests that passed while the system was broken.
