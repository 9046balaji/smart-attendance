# 08 — Operations, CLI Reference and Runbooks

Operator's runbook for SmartClass EAP: how to bring the stack up, what every
command-line flag does, and step-by-step procedures for the things that go
wrong at 2 a.m.

Siblings: [`01-architecture.md`](01-architecture.md) ·
[`02-enrollment-pipeline.md`](02-enrollment-pipeline.md) ·
[`05-data-model.md`](05-data-model.md) ·
[`07-edge-deployment.md`](07-edge-deployment.md) ·
[`09-performance.md`](09-performance.md) ·
[`11-testing-and-verification.md`](11-testing-and-verification.md)

All commands below are run from the repository root
(`smartclass_enrollment_augmentation/`), where `docker-compose.yml` lives.

---

## 1. Deployment topology

```mermaid
flowchart TB
    subgraph host["Docker host — network: smartclass-network (bridge)"]
        subgraph always["Always-on services"]
            db["hub-db<br/>smartclass/eap-hub-db<br/>127.0.0.1:5432 to 5432<br/>pg_isready healthcheck"]
            mc["model-cache<br/>smartclass/eap-model-cache<br/>127.0.0.1:7000 to 7000<br/>GET /health · GPU reserved"]
            api["edge-api<br/>smartclass/eap-edge-server<br/>127.0.0.1:8000 to 8000<br/>GET /health · WORKERS=4"]
            mon["monitoring<br/>smartclass/eap-monitoring<br/>127.0.0.1:8001 to 8001<br/>GET /health · WORKERS=2"]
        end
        subgraph batch["On-demand"]
            enr["enrollment<br/>smartclass/eap-enrollment<br/>restart: no · GPU reserved<br/>ENTRYPOINT python"]
        end
    end

    subgraph vols["Named volumes"]
        v1[("hub-db-data<br/>hub-db-logs")]
        v2[("model-cache to /models")]
        v3[("edge-bundle-cache<br/>/cache/bundles")]
        v4[("faiss-bundles")]
        v5[("enrollment-logs<br/>monitoring-logs")]
    end

    subgraph binds["Bind mounts (host to container, :ro)"]
        b1["./pipeline ./utils ./hub ./edge ./tests"]
        b2["./enroll.py ./compile_edge.py<br/>./build_manifests.py ./benchmark_enrollment.py"]
        b3["./input to /input · ./photos to /app/photos<br/>./config to /config · ./models to /app/models"]
    end

    db -->|depends_on: healthy| api
    mc -->|depends_on: healthy| api
    api -->|depends_on: healthy| mon
    db -->|depends_on: healthy| enr
    mc -->|depends_on: healthy| enr

    db --- v1
    mc --- v2
    api --- v3
    enr -->|rw /output/faiss_bundle| v4
    v4 -->|ro /output/faiss_bundle| api
    v4 -->|ro /data/metrics| mon
    enr --- v5
    binds --> enr
```

### 1.1 Service-by-service

| Service | Image | Dockerfile | Port (host → container) | Healthcheck | Limits / reservations |
|---|---|---|---|---|---|
| `hub-db` | `smartclass/eap-hub-db:${VERSION:-latest}` | `docker/Dockerfile.hub-db` (PostgreSQL 16) | `127.0.0.1:${DB_PORT:-5432}` → `5432` | `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB`, interval 10 s / timeout 5 s / retries 5 / start_period 40 s | limits 4 CPU, 8 G; reservations 2 CPU, 4 G |
| `model-cache` | `smartclass/eap-model-cache` | `docker/Dockerfile.model-cache` | `127.0.0.1:${MODEL_CACHE_PORT:-7000}` → `7000` | `curl -f http://127.0.0.1:7000/health`, 20 s / 10 s / 3 / 30 s | limits 2 CPU, 4 G; reservations 1 CPU, 2 G **+ all NVIDIA GPUs** |
| `edge-api` | `smartclass/eap-edge-server` | `docker/Dockerfile.edge-bundle-server` | `127.0.0.1:${EDGE_API_PORT:-8000}` → `8000` | `curl -f http://127.0.0.1:8000/health`, 15 s / 5 s / 3 / 30 s | limits 2 CPU, 2 G; reservations 1 CPU, 1 G |
| `monitoring` | `smartclass/eap-monitoring` | `docker/Dockerfile.monitoring-dashboard` | `127.0.0.1:${MONITORING_PORT:-8001}` → `8001` | `curl -f http://127.0.0.1:8001/health`, 20 s / 5 s / 3 / 30 s | limits 1 CPU, 1 G; reservations 0.5 CPU, 512 M |
| `enrollment` | `smartclass/eap-enrollment` | `docker/Dockerfile.enrollment` | none | none (batch job, `restart: "no"`) | limits 8 CPU, 16 G; reservations 4 CPU, 8 G **+ all NVIDIA GPUs** |

All five services join the `smartclass-network` bridge and log to the
`json-file` driver (`max-size: 100m`; `max-file: 5`, or `10` for `enrollment`).
Every published port is bound to `127.0.0.1` — nothing is reachable from the
LAN without an explicit reverse proxy.

### 1.2 Environment variables

**`hub-db`** — `POSTGRES_DB` (`eap_hub`), `POSTGRES_USER` (`eap_admin`),
`POSTGRES_PASSWORD` (`eap_password` default — override it),
`POSTGRES_INITDB_ARGS="-c max_connections=200 -c shared_buffers=256MB"`, `TZ=UTC`.
Init SQL is bind-mounted read-only from `./docker/init-db` into
`/docker-entrypoint-initdb.d`.

**`model-cache`** — `MODEL_SERVER_PORT=7000`, `MODEL_SERVER_HOST=0.0.0.0`,
`MODELS_DIR=/models`, `LOG_LEVEL`, `PYTHONUNBUFFERED=1`, `TZ=UTC`.

**`edge-api`** — `DATABASE_URL` (built from the POSTGRES_* vars, host `hub-db`),
`API_PORT=8000`, `API_HOST=0.0.0.0`, `BUNDLE_CACHE_DIR=/cache/bundles`,
`WORKERS=4`, `RATE_LIMIT_ENABLED=true`, `RATE_LIMIT_REQUESTS=100`,
`RATE_LIMIT_PERIOD=60`, `LOG_LEVEL`, `PYTHONUNBUFFERED=1`, `TZ=UTC`.

**`monitoring`** — `DASHBOARD_PORT=8001`, `DASHBOARD_HOST=0.0.0.0`,
`METRICS_DIR=/data/metrics`, `AUDIT_LOG_PATH=/data/metrics/audit_log.jsonl`,
`WORKERS=2`, `LOG_LEVEL`, `PYTHONUNBUFFERED=1`, `TZ=UTC`.

**`enrollment`** — `DATABASE_URL`, `NVIDIA_API_KEY` (optional; cloud restoration
only), `EAP_AUDIT_PSEUDONYM_KEY`, `LOG_LEVEL`, `PYTHONUNBUFFERED=1`, `TZ=UTC`.
Baked into the image by `docker/Dockerfile.enrollment`:
`PYTHONPATH=/app/deps:/app`, `NO_ALBUMENTATIONS_UPDATE=1`,
`NVIDIA_VISIBLE_DEVICES=all`, `NVIDIA_DRIVER_CAPABILITIES=compute,utility`,
`MPLCONFIGDIR=/tmp/matplotlib`, and an `LD_LIBRARY_PATH` pointing at the
pip-installed CUDA runtime, cuBLAS, cuDNN, cuRAND and cuFFT libraries under
`/app/deps/nvidia/`. The container runs as unprivileged UID/GID `65532`, its
`ENTRYPOINT` is `python` and its default `CMD` is `enroll.py` — so every
`docker compose run enrollment …` line below starts with a script name.

> **`EAP_AUDIT_PSEUDONYM_KEY` must be set in `.env`.** It keys the HMAC that
> pseudonymises student IDs in the audit trail. Left unset, audit
> pseudonymisation runs **unkeyed** and warns — and because student IDs are a
> small, highly structured space (e.g. `221FA18101`), an unkeyed SHA-256 digest
> is reversible by enumeration in seconds and gives no DPDP-grade protection.
> Generate one with:
> `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

### 1.3 Volumes and bind mounts — what needs a rebuild

Named volumes: `hub-db-data`, `hub-db-logs`, `model-cache`,
`edge-bundle-cache`, `faiss-bundles`, `enrollment-logs`, `monitoring-logs` (all
`driver: local`). `faiss-bundles` is the shared artefact volume: `enrollment`
writes it at `/output/faiss_bundle`, `edge-api` reads it read-only at
`/output/faiss_bundle`, and `monitoring` reads it read-only at `/data/metrics`.

The `enrollment` service bind-mounts the working tree read-only:

| Host path | Container path |
|---|---|
| `./pipeline` | `/app/pipeline` |
| `./utils` | `/app/utils` |
| `./hub` | `/app/hub` |
| `./edge` | `/app/edge` |
| `./tests` | `/app/tests` |
| `./enroll.py` | `/app/enroll.py` |
| `./compile_edge.py` | `/app/compile_edge.py` |
| `./build_manifests.py` | `/app/build_manifests.py` |
| `./benchmark_enrollment.py` | `/app/benchmark_enrollment.py` |
| `./input` | `/input` |
| `./photos` | `/app/photos` |
| `./config` | `/config` |
| `./models` | `/app/models` |

**Iteration rule.** A change under a mounted directory (`pipeline/`, `utils/`,
`hub/`, `edge/`, `tests/`) or to one of the four mounted scripts takes effect on
the **next `docker compose run`** — no rebuild. Anything *not* mounted requires
`docker compose build enrollment`: that includes `requirements.txt`, the
`docker/` files themselves, and any new top-level script you add — a new
`foo.py` at the repo root is *not* visible until you either add a bind mount for
it or rebuild, since only the four named scripts are mounted.

`./edge` is mounted deliberately. Without it the container silently ran the
`edge_compiler` baked into the image at build time, so a `compile_edge` run
reported the old aggregation mode and produced a different bundle than the
working tree specified.

---

## 2. GPU access

GPU comes from the Compose `deploy.resources.reservations.devices` block on the
`model-cache` and `enrollment` services:

```yaml
devices:
  - driver: nvidia
    count: all
    capabilities: [gpu]
```

> **`docker compose run` does NOT accept a `--gpus` flag.** Passing one fails
> immediately with `unknown flag: --gpus`. The reservation in
> `docker-compose.yml` is the only GPU wiring you need — do not try to add
> `--gpus all` to a Compose command. (`docker run` — the plain engine command —
> is a different program and does take `--gpus`.)

Verify the GPU actually reaches the container:

```powershell
# 1. Driver visibility
docker compose run --rm --entrypoint nvidia-smi enrollment -L
# Expected: GPU 0: NVIDIA GeForce RTX 4050 Laptop GPU

# 2. ONNX Runtime provider list
docker compose run --rm --entrypoint python enrollment -c "import onnxruntime; print(onnxruntime.get_available_providers())"
# Expected: ['TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider']

# 3. A real session — the providers actually bound to the recognizer
docker compose run --rm --entrypoint python enrollment -c "import onnxruntime as ort; s=ort.InferenceSession('/app/models/w600k_r50.onnx', providers=['CUDAExecutionProvider','CPUExecutionProvider']); print(s.get_providers())"
# Expected: ['CUDAExecutionProvider', 'CPUExecutionProvider']
```

Step 2 listing `CUDAExecutionProvider` only proves the package was built with
CUDA. Step 3 is the one that matters: if the session falls back to
`['CPUExecutionProvider']` alone, the CUDA/cuDNN libraries under
`/app/deps/nvidia/` did not load and the run will be slow but silent about it.

`enroll.py --gpu` sets `pipeline.use_gpu = true` in the loaded config; the
config default is already `use_gpu: true`, so `--gpu` is an explicit
belt-and-braces override rather than the only switch.

---

## 3. CLI reference

```mermaid
flowchart TD
    Q1{"What are you doing?"} -->|"Enrol a whole cohort"| FULL["--mode full<br/>+ --gpu"]
    Q1 -->|"Add students to an<br/>existing cohort"| INC["--mode incremental<br/>MUST also choose<br/>--compile-edge or --no-compile-edge"]
    Q1 -->|"Replace one student's photo"| UPD["--mode update_student<br/>--student-id X"]
    Q1 -->|"Student changed section"| MV["--mode move_student<br/>--student-id X --move-to PATH"]
    Q1 -->|"Student left"| DEL{"Recoverable?"}
    Q1 -->|"Undo a deletion"| RE["--mode reactivate_student<br/>--reactivate-embeddings"]
    Q1 -->|"Many changes at once"| BULK["--mode bulk_actions<br/>--changes-csv FILE"]

    DEL -->|yes| SOFT["--mode delete_student<br/>soft, reversible"]
    DEL -->|"no, erase"| HARD["--mode delete_student<br/>--hard-delete"]

    FULL --> CE["Then compile a deployable<br/>bundle from the Hub"]
    INC --> CE
    UPD --> CE
    MV --> CE
    SOFT --> CE
    HARD --> CE
    RE --> CE

    style INC fill:#fff3cd,stroke:#856404
    style CE fill:#d4edda,stroke:#155724
```

Every mutating mode requires a **recompile** before it reaches an edge node — HNSW has no in-place
deletion. See [`07-edge-deployment.md`](07-edge-deployment.md).

### 3.1 `enroll.py`

Invoked in the container as `docker compose run --rm enrollment enroll.py …`
(the image `ENTRYPOINT` is `python`).

#### Core flags

| Flag | Purpose | Default |
|---|---|---|
| `--config PATH` | Path to `eap_config.yaml`. | `<script_dir>/config/eap_config.yaml` |
| `--input PATH` | Students CSV manifest. Required for `--mode full`, `incremental`, `update_student`. A missing file exits 1 with `[ERROR] Input CSV not found: …`. | none |
| `--output DIR` | Output directory for the FAISS bundle. | `$EAP_OUTPUT_DIR`, else `./faiss_bundle/` |
| `--save-variants DIR` | Write augmented variant images to `DIR`, one sub-folder per student named `<roll>_<Name>/` (e.g. `R042_Arun-Kumar/`), each containing `accepted/` and `variants_manifest.txt` with similarity scores. For visual QA of the augmentation tiers. | `$EAP_SAVE_VARIANTS_DIR` (blank ⇒ off) |
| `--no-tier2` | Disable Tier-2 pose/geometry augmentation — sets `pipeline.enable_tier2 = false`. Also the way to sidestep a broken MediaPipe landmarker without `--allow-degraded`. | off |
| `--resume` | Resume from the last checkpoint under `<output>/checkpoints/` if one exists. | off |
| `--gpu` | Use GPU for ONNX inference (CUDA required) — sets `pipeline.use_gpu = true`. | off (config default is already `true`) |
| `--profile` | Print a detailed latency/telemetry profiling summary table when the run completes. | off |
| `--seed N` | Override `pipeline.random_seed`. | config value (`42`) |
| `--log-level {DEBUG,INFO,WARNING,ERROR}` | Override `logging.log_level`. | config value (`INFO`) |

#### Mode and lifecycle flags

| Flag | Purpose | Default |
|---|---|---|
| `--mode M` | One of `full`, `incremental`, `update_student`, `move_student`, `delete_student`, `reactivate_student`, `bulk_actions`. | `full` |
| `--target PATH` | Hierarchy path for edge compilation, e.g. `2026/CSE/A`. Accepts comma-separated targets for a one-run multi-compile. Also filters logging to a section. **Required with `--compile-edge`** for the enrollment modes; the lifecycle modes (`move_student`, `delete_student`, `reactivate_student`, `bulk_actions`) auto-compile the impacted targets when it is omitted. | none |
| `--student-id ID` | Institution student ID. Required for `update_student`, `move_student`, `delete_student`, `reactivate_student`. | none |
| `--move-to PATH` | Destination section path for `--mode move_student`, e.g. `2026/CSE/B`. Required with that mode. | none |
| `--hard-delete` | With `--mode delete_student`: permanently delete the student **and** their embeddings instead of deactivating. Irreversible — `reactivate_student` cannot bring back a hard-deleted record. | off (soft delete) |
| `--keep-embeddings-active` | With a soft delete: deactivate the student record but leave embeddings active. **Not recommended** — the student keeps being recognised at the edge. | off |
| `--reactivate-embeddings` | With `--mode reactivate_student`: reactivate all the student's embeddings too, not just the student row. Needed whenever the soft delete was performed *without* `--keep-embeddings-active` (i.e. the normal case). | off |
| `--changes-csv FILE` | Batch file for `--mode bulk_actions`. Supported `operation` values: `enroll`, `update`, `move`, `delete`, `reactivate`; the remaining columns are operation-specific, with `student_id` the common key. Required with that mode; a missing file exits 1. | none |
| `--continue-on-error` | With `--mode bulk_actions`: keep processing remaining rows after a row fails, instead of aborting the batch. | off |
| `--allow-degraded` | Proceed even when a stage requested in the config failed to initialise (MediaPipe pose synthesis, the CVLFace secondary validator, the classroom compositor). Without it such a run aborts, because it would silently enrol students from a reduced augmentation set while still reporting success. With it, the run logs a `PROCEEDING DEGRADED` error and continues — bundles built this way are **not** comparable to full-pipeline bundles. | off |
| `--session-version N` | Temporal session number for the Hub dual-write. `2` for a six-month face update, `3` for the following-year update, and so on. Old sessions remain active — this is multi-session identity tracking, not a replacement. | `1` |

#### Edge compilation flags

`--compile-edge` and `--no-compile-edge` form a mutually exclusive group, and
the underlying default is `None` — "the operator did not decide" — which is
distinct from an explicit `--no-compile-edge`.

| Flag | Purpose | Default |
|---|---|---|
| `--compile-edge` | After enrolling, compile a deployable edge bundle **from the Hub DB**. Requires `--target` in the enrollment modes. | undecided (`None`) |
| `--no-compile-edge` | Skip edge compilation. A valid answer (CI, or compiling later); an incremental run then yields only a clearly-marked `partial_bundle/`. | — |
| `--edge-output DIR` | Where the compiled edge bundle is written. | `<output>/edge_bundle/` |

#### Flag interactions and validation (all exit code 2 via `parser.error`)

- `--mode full|incremental|update_student` without `--input`.
- `--mode update_student` without `--student-id`.
- `--mode move_student` without both `--student-id` and `--move-to`.
- `--mode delete_student|reactivate_student` without `--student-id`.
- `--mode bulk_actions` without `--changes-csv`.
- `--compile-edge` without `--target`, *except* in `move_student`,
  `delete_student`, `reactivate_student`, `bulk_actions`.
- **`--mode incremental` with neither `--compile-edge` nor `--no-compile-edge`.**
  See §6.4 — this is deliberate, not a bug.

### 3.2 `--mode` reference

| Mode | What it does | Required flags | Notes |
|---|---|---|---|
| `full` | Enrol every student in the CSV. The normal first-time cohort run. | `--input` | Default mode. |
| `incremental` | Enrol only students in the CSV that are not already in the Hub DB. | `--input`, plus an explicit `--compile-edge`/`--no-compile-edge` | Its own FAISS output contains **only** the new students; never deploy it. |
| `update_student` | Re-enrol one student from a new photo. | `--input`, `--student-id` | Pair with `--session-version 2` for a six-month face refresh. |
| `move_student` | Move a student to the section path given by `--move-to`. | `--student-id`, `--move-to` | Can auto-compile impacted targets when `--target` is omitted. |
| `delete_student` | Deactivate (soft) or, with `--hard-delete`, permanently remove the student and their embeddings. | `--student-id` | `--keep-embeddings-active` weakens the soft delete; avoid. |
| `reactivate_student` | Reactivate a soft-deleted student record. | `--student-id` | Add `--reactivate-embeddings` to restore recognition. |
| `bulk_actions` | Apply many `enroll`/`update`/`move`/`delete`/`reactivate` operations from a CSV. | `--changes-csv` | `--continue-on-error` to survive bad rows. |

### 3.3 Which mode do I need?

```mermaid
flowchart TD
    S{"What changed?"} --> A["Brand-new cohort,<br/>nothing in the Hub DB yet"]
    S --> B["A few students joined<br/>an enrolled cohort"]
    S --> C["One student's face<br/>needs re-capturing"]
    S --> D["A student changed section"]
    S --> E["A student left / was suspended"]
    S --> F["A suspended student returned"]
    S --> G["Dozens of mixed changes<br/>from the registrar"]

    A --> A1["--mode full --input … --gpu"]
    B --> B1["--mode incremental --input …"]
    B1 --> B2{"Deployable bundle<br/>needed now?"}
    B2 -->|yes| B3["--compile-edge --target YEAR/BRANCH/SECTION"]
    B2 -->|later| B4["--no-compile-edge, then<br/>compile_edge.py --target … --output …"]
    C --> C1["--mode update_student --student-id ID"]
    C1 --> C2{"Six-month<br/>refresh?"}
    C2 -->|yes| C3["add --session-version 2"]
    C2 -->|"no, fixing a bad photo"| C4["leave --session-version 1"]
    D --> D1["--mode move_student --student-id ID<br/>--move-to YEAR/BRANCH/SECTION"]
    E --> E1{"Permanent<br/>erasure?"}
    E1 -->|"no — reversible"| E2["--mode delete_student --student-id ID"]
    E1 -->|"yes — erasure request"| E3["--mode delete_student --student-id ID --hard-delete"]
    F --> F1["--mode reactivate_student --student-id ID<br/>--reactivate-embeddings"]
    G --> G1["--mode bulk_actions --changes-csv …<br/>--continue-on-error"]

    A1 --> Z["Recompile the edge bundle<br/>and redeploy — see 07-edge-deployment.md"]
    B3 --> Z
    B4 --> Z
    C3 --> Z
    C4 --> Z
    D1 --> Z
    E2 --> Z
    E3 --> Z
    F1 --> Z
    G1 --> Z
```

### 3.4 `compile_edge.py`

Compiles a deployable FAISS bundle **from the Hub database** — the only source
that contains every enrolled student.

```
python compile_edge.py --target 2026/CSE/A --output ./bundles/room_101/
```

| Flag | Purpose | Default |
|---|---|---|
| `--target` (required) | Hierarchy path (`2026/CSE/A`, `2026/CSE`) or `ALL`. | — |
| `--output` (required) | Output directory for the compiled FAISS bundle. | — |
| `--db-url` | PostgreSQL URL; overrides the `DATABASE_URL` env var. | `$DATABASE_URL` |
| `--log-level {DEBUG,INFO,WARNING,ERROR}` | Logging level. | `INFO` |

Output bundle contents: `faiss_index.bin` (IndexFlatIP, 512-dim, L2-normalised),
`student_map.json` (schema v2 with multi-session `embedding_indices`),
`bundle_manifest.json` (SHA-256 checksums + metadata). See
[`07-edge-deployment.md`](07-edge-deployment.md).

### 3.5 `validate_photos.py`

Pre-enrolment photo quality gate. Run it *before* a cohort so bad photos are
caught in minutes rather than mid-enrolment.

| Flag | Purpose | Default |
|---|---|---|
| `--input` (required) | Students CSV. | — |
| `--gpu` | Use GPU for SCRFD detection. | off |
| `--output-dir` | Report output directory (a CSV plus a searchable HTML report). | `validation_output` |

**Exits 1 when any student is `REJECT`**, printing
`[EAP] N student(s) need new photos before enrollment.` — so it is safe to chain
into CI as a gate. It loads the detector named by `models.detector` in the
config and honours `detector.mode`.

### 3.6 `build_manifests.py`

Builds an EAP-format students CSV from raw institutional exports.

| Flag | Purpose | Default |
|---|---|---|
| `--data-files` (required, 1+) | VFSTR student detail CSV/XLSX files. | — |
| `--photo-dir` (required) | Root photo directory; photos named by `Registerno` or `Vuid`. | — |
| `--output` | Output EAP CSV path. | `all_students.csv` |
| `--no-photo-warn` | Suppress missing-photo warnings. | off |

### 3.7 `benchmark_enrollment.py`

| Flag | Purpose | Default |
|---|---|---|
| `--input` (required) | Input CSV manifest. | — |
| `--output` | Output directory. | `/output/benchmark_bundle` |
| `--db-url` | PostgreSQL connection string. | `$DATABASE_URL` |
| `--limit N` | Cap the student count; `0` means all. | `0` |

Numbers it produces belong in [`09-performance.md`](09-performance.md).

### 3.8 `download_models.py`

No flags — run it once on the host to populate `./models/`. It downloads
`face_landmarker.task` (MediaPipe) and `codeformer.pth` by direct URL, then
pulls from Hugging Face:

| Weight | Role |
|---|---|
| `scrfd_10g_bnkps.onnx` | Detector — the one `eap_config.yaml` uses |
| `scrfd_2.5g_bnkps.onnx` | Lighter detector fallback (loader defaults, tests) |
| `w600k_r50.onnx` | **Active enrollment recognizer** (`models.recognizer`) |
| `w600k_mbf.onnx` | Lighter edge-oriented recognizer alternative |
| `minifasnet_v2.onnx` | Liveness / anti-spoofing gate |
| `adaface_ir_18.pt` | AdaFace backbone — CVLFace validator and the main system's ensemble |

Existing files are skipped, so re-running it is cheap and idempotent. The Hugging
Face half is skipped with a warning if `huggingface_hub` is not installed
(`pip install huggingface_hub`).

> `w600k_r50.onnx` was previously **absent** from this manifest even though it is
> the recognizer the shipped config points at, so a fresh checkout could run this
> script and still be unable to enrol. It is now fetched from
> `deepghs/insightface → buffalo_l/w600k_r50.onnx`.

**Weights no longer fetched.** `inswapper_128.onnx` (529 MB, a face-swapping /
deepfake generator) and `1k3d68.onnx` (137 MB, a 3D landmark model) had no
consumer anywhere in the repository. They are listed in `RETIRED_MODELS` with
the reason, and any existing local copies were moved to `models/bin/` rather
than deleted.

`glintr100.onnx` (249 MB) looks unused from inside this directory but is **not**
retired: it is the ArcFace backbone for the main system's edge ensemble, wired
in `config/edge_config.yaml` (`arcface.model_path` and
`vlm_reviewer.arcface_model_path`). Removing it breaks that path.

### 3.9 `python -m hub.drift_healer`

DBSCAN-based self-healing worker that finds and deactivates drifted embeddings.

| Flag | Purpose | Default |
|---|---|---|
| `--target` (required) | Section path (`2026/CSE/A`) or `ALL`. | — |
| `--dry-run` | Report drift without deactivating. | off — but see below |
| `--auto-heal` | Actually deactivate drifted embeddings. | off |
| `--eps` | DBSCAN radius in cosine distance. | `0.30` |
| `--min-samples` | DBSCAN minimum core cluster size. | `3` |
| `--max-drift-ratio` | Outlier ratio above which a student is flagged for re-enrolment. | `0.40` |
| `--report-dir` | Healing report output directory. | `./faiss_bundle/healing_reports/` |

**Safety default:** the effective dry-run is `--dry-run OR NOT --auto-heal`. So
without `--auto-heal` the tool never writes, whether or not you passed
`--dry-run`. Config defaults live under `drift_healing:` in
`config/eap_config.yaml` (including `min_embeddings: 5`, below which a student
is skipped).

---

## 4. Input format — the students CSV

Parsed by `load_student_csv()` in `utils/io_helpers.py`.

**Required columns:** `student_id`, `photo_path`, `year`, `section`, **and one
of** `branch` / `department` (treated as aliases; `branch` wins if both are
present). A missing required column raises `ValueError` naming the missing set,
and a missing `branch`/`department` raises
`CSV missing required institutional column: provide either 'branch' or 'department'`.

**Optional columns:** `name`, `roll_number`, `dob` (defaults to an empty
string), `target_path`.

The file is read as `utf-8-sig`, so an Excel-exported BOM is tolerated, and
header names are stripped before the required-column check. Extra columns (e.g.
`reg_number`) are ignored.

**Row-level behaviour.** Rows are numbered from 2 (line 1 is the header). A row
is logged as a warning and **skipped** — not fatal — when `student_id`,
`photo_path`, `branch`/`department`, `year` or `section` is empty, or when
`year` is not an integer.

**Path resolution**, in order:

1. Backslashes are normalised to forward slashes, so a Windows-authored
   `C:\…\photos\sec-a\221FA18101_X.png` becomes a forward-slash path.
2. If the result contains `/photos/`, everything before that segment is dropped,
   leaving a path starting `photos/…`. This is what lets a CSV written on the
   Windows host work unchanged inside the container, where the tree is mounted
   at `/app/photos`.
3. If the path is still not absolute: use it as-is if it resolves relative to
   the CWD (in the container the CWD is `/app`, so `photos/…` hits
   `/app/photos/…`); else try `/app/<path>`; else resolve it relative to the CSV
   file's own directory.

**Path-traversal guard (SEC-01).** The resolved path is canonicalised with
`os.path.realpath()` — collapsing `..` and symlinks — and must lie under one of
two trusted roots: `$EAP_PROJECT_ROOT` (set by `enroll.py` at startup, falling
back to the CWD) or the CSV file's own directory. Anything outside both raises
`Row N (student X): photo_path escapes trusted roots. Rejected for security: …`
and aborts the run, so a hostile manifest cannot read `../../../../etc/passwd`.

Example (the shipped `input/students_test.csv`):

```csv
student_id,name,roll_number,reg_number,branch,year,section,photo_path
221FA18101,VANTAKU SUHAS,221FA18101,221FA18101,AIML,3,A,C:\...\photos\sec-a\221FA18101_VANTAKU_SUHAS.png
```

---

## 5. Runbooks

```mermaid
flowchart LR
    R1["1. First-time setup"] --> R2["2. Enrol a cohort"]
    R2 --> R3["3. Add students"]
    R2 --> R7["7. Work the<br/>review queue"]
    R3 --> R4["4. Move / delete /<br/>reactivate"]
    R2 --> R5["5. Six-month update<br/>--session-version 2"]
    R2 --> R6["6. Resume a crashed run<br/>--resume"]
    R4 --> R8["8. Drift healing<br/>dry-run first"]
    R3 --> R9["9. Rebuild after editing<br/>a non-mounted directory"]

    style R7 fill:#fff3cd,stroke:#856404
```

### Runbook 1 — First-time setup

```powershell
# 1. Fetch model weights onto the host (populates ./models/, idempotent)
python download_models.py

# 2. Create the environment file
Copy-Item .env.example .env

# 3. Generate the audit pseudonymisation key
python -c "import secrets; print(secrets.token_urlsafe(48))"
#    Then edit .env and replace every CHANGE_ME —
#      POSTGRES_PASSWORD, DATABASE_URL, EAP_AUDIT_PSEUDONYM_KEY

# 4. Build the images
docker compose build

# 5. Bring up the always-on services (enrollment is on-demand, not started here)
docker compose up -d hub-db model-cache edge-api monitoring

# 6. Wait for health, then verify
docker compose ps
docker compose exec hub-db pg_isready -U eap_admin -d eap_hub
Invoke-WebRequest http://127.0.0.1:7000/health -UseBasicParsing | Select-Object -Expand StatusCode
Invoke-WebRequest http://127.0.0.1:8000/health -UseBasicParsing | Select-Object -Expand StatusCode
Invoke-WebRequest http://127.0.0.1:8001/health -UseBasicParsing | Select-Object -Expand StatusCode

# 7. Verify the GPU reaches the enrollment container (see section 2)
docker compose run --rm --entrypoint nvidia-smi enrollment -L
```

`docker compose ps` should show `hub-db`, `model-cache`, `edge-api` and
`monitoring` as `healthy`. `edge-api` will not start until both `hub-db` and
`model-cache` are healthy, and `monitoring` waits on `edge-api`; a stuck
`monitoring` is usually an unhealthy `edge-api` upstream.

### Runbook 2 — Enrol a new cohort end to end

```powershell
# 1. Build the manifest from the registrar's export (skip if you already have one)
python build_manifests.py --data-files .\data\cohort_2026.xlsx --photo-dir .\photos --output .\input\cohort_2026.csv

# 2. Gate on photo quality — exits 1 if any photo is REJECT
docker compose run --rm enrollment validate_photos.py --input /input/cohort_2026.csv --gpu --output-dir /output/faiss_bundle/validation

# 3. Full enrolment with GPU, profiling, and variant dumps for QA
docker compose run --rm enrollment enroll.py `
  --mode full `
  --input /input/cohort_2026.csv `
  --output /output/faiss_bundle `
  --gpu --profile `
  --save-variants /output/faiss_bundle/variants

# 4. Compile the deployable bundle from the Hub DB
docker compose run --rm enrollment compile_edge.py --target 2026/CSE/A --output /output/faiss_bundle/edge_bundle/2026_CSE_A

# 5. Handle anything that landed in the review queue (Runbook 7)
# 6. Deploy — see 07-edge-deployment.md
```

Reference point from a verified run: a **360-student cohort enrols in 6m10s on
an RTX 4050 Laptop (6 GB) — 337 enrolled, 23 queued for review; throughput
0.93 students/sec, i.e. roughly 3 hours per 10,000 students.** Use that to size
a maintenance window; see [`09-performance.md`](09-performance.md) for the
breakdown.

Steps 3 and 4 can be collapsed into one command by adding
`--compile-edge --target 2026/CSE/A` to step 3.

### Runbook 3 — Add students to an existing cohort

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant CLI as enroll.py --mode incremental
    participant Hub as hub-db (PostgreSQL)
    participant CE as compile_edge.py
    participant Edge as Classroom edge device

    Op->>CLI: --input new_students.csv --compile-edge --target 2026/CSE/A
    CLI->>Hub: which of these student_ids already exist?
    Hub-->>CLI: 12 known, 8 new
    Note over CLI: only the 8 new students are augmented and embedded
    CLI->>Hub: dual-write embeddings (session_version=1)
    CLI-->>Op: partial FAISS output — 8 students only, NOT deployable
    CLI->>CE: auto-invoke compile for target 2026/CSE/A
    CE->>Hub: SELECT all active embeddings under 2026/CSE/A
    Hub-->>CE: the whole section, old students included
    CE-->>Op: edge_bundle/ — faiss_index.bin + student_map.json + bundle_manifest.json
    Op->>Edge: deploy the compiled bundle (never the incremental output)
    Edge-->>Op: every student in the section recognised
```

```powershell
docker compose run --rm enrollment enroll.py `
  --mode incremental `
  --input /input/new_students.csv `
  --output /output/faiss_bundle `
  --gpu `
  --compile-edge --target 2026/CSE/A
```

Or defer the compile:

```powershell
docker compose run --rm enrollment enroll.py --mode incremental --input /input/new_students.csv --output /output/faiss_bundle --gpu --no-compile-edge
# later:
docker compose run --rm enrollment compile_edge.py --target 2026/CSE/A --output /output/faiss_bundle/edge_bundle/2026_CSE_A
```

> **Why the incremental output must never be deployed.** An incremental run only
> ever builds a FAISS fragment containing the students it just processed.
> Deploying that fragment replaces the classroom index and wipes recognition for
> the entire already-enrolled cohort. The deployable bundle must be compiled
> from the Hub DB, which is the only complete record. With `--no-compile-edge`
> the run writes to a clearly-marked `partial_bundle/` sub-directory precisely
> so it cannot be mistaken for a deployable artefact.

### Runbook 4 — Student lifecycle changes

Every one of these changes the Hub DB. **None of them reaches the classroom
until the affected section's edge bundle is recompiled and redeployed.** The
lifecycle modes can auto-compile the impacted targets when `--target` is
omitted; pass `--compile-edge` to be explicit.

```powershell
# Move a student to another section
docker compose run --rm enrollment enroll.py --mode move_student --student-id 221FA18101 --move-to 2026/CSE/B --compile-edge

# Soft delete (reversible) — deactivates the student AND their embeddings
docker compose run --rm enrollment enroll.py --mode delete_student --student-id 221FA18101 --compile-edge

# Reactivate — --reactivate-embeddings is required for recognition to return
docker compose run --rm enrollment enroll.py --mode reactivate_student --student-id 221FA18101 --reactivate-embeddings --compile-edge

# Hard delete (IRREVERSIBLE) — erasure request; no reactivation is possible afterwards
docker compose run --rm enrollment enroll.py --mode delete_student --student-id 221FA18101 --hard-delete --compile-edge
```

Then recompile and redeploy the sections involved:

```powershell
docker compose run --rm enrollment compile_edge.py --target 2026/CSE/A --output /output/faiss_bundle/edge_bundle/2026_CSE_A
docker compose run --rm enrollment compile_edge.py --target 2026/CSE/B --output /output/faiss_bundle/edge_bundle/2026_CSE_B
```

A `move_student` touches **two** sections — source and destination — so both
need recompiling and redeploying. Avoid `--keep-embeddings-active` on a delete:
it leaves the student recognisable at the edge, which is almost never what a
deletion request means.

### Runbook 5 — Six-month face update

Faces change; the Hub keeps every session so old and new appearances both match.

```powershell
# One student
docker compose run --rm enrollment enroll.py `
  --mode update_student `
  --input /input/refresh_2026H2.csv `
  --student-id 221FA18101 `
  --session-version 2 `
  --gpu --compile-edge --target 2026/CSE/A

# A whole cohort's refresh, via bulk_actions with operation=update rows
docker compose run --rm enrollment enroll.py `
  --mode bulk_actions `
  --changes-csv /input/refresh_2026H2_changes.csv `
  --session-version 2 `
  --continue-on-error --gpu --compile-edge
```

`--session-version 2` writes a second session alongside session 1; the previous
session stays active, and `student_map.json` carries multi-session
`embedding_indices` (see [`05-data-model.md`](05-data-model.md)). Use `3` for
the following-year refresh, and so on. Recompile and redeploy afterwards.

### Runbook 6 — Recover from a crashed run

Checkpoints are written under `<output>/checkpoints/` as `checkpoint.json`
(processing state), `checkpoint_index.bin` and `checkpoint_student_map.json`,
every `pipeline.checkpoint_every` students — currently **10**, so a crash at
student 69 resumes from student 60.

```powershell
# 1. Confirm a checkpoint exists
docker compose run --rm --entrypoint ls enrollment -l /output/faiss_bundle/checkpoints

# 2. Re-run the SAME command with --resume added
docker compose run --rm enrollment enroll.py `
  --mode full `
  --input /input/cohort_2026.csv `
  --output /output/faiss_bundle `
  --gpu --resume
```

Keep `--input`, `--output`, `--seed` and `--mode` identical to the crashed run —
the checkpoint indexes into the same manifest. For institutional batches of
1000+ students, raise `pipeline.checkpoint_every` to 100–500 in
`config/eap_config.yaml` to cut checkpoint overhead; the trade-off is more
re-work after a crash.

### Runbook 7 — Handle the manual review queue

Ambiguous spoof detections, source-quality failures and detection failures are
routed to a CSV instead of being hard-rejected, so a human decides.

```powershell
# 1. Read the queue (written to <output>/manual_review_queue.csv)
docker compose run --rm --entrypoint cat enrollment /output/faiss_bundle/manual_review_queue.csv
```

Columns: `student_id`, `name`, `roll_number`, `photo_path`, `reason`,
`timestamp` (UTC ISO-8601). The `reason` prefix tells you what to do:

| `reason` prefix | Meaning | Action |
|---|---|---|
| `source_quality: …` | The source photo failed the quality gate. | Re-capture the photo. |
| `detection_failed: …` | No usable face was detected. | Re-capture; check crop, framing and lighting. |
| `unexpected_error: <Type>: …` | An exception while processing that student. | Investigate — usually a corrupt image, occasionally a bug. |
| *(spoof text)* | Ambiguous anti-spoof result, e.g. screen glare. | Inspect the photo; approve by re-enrolling, or reject. |

```powershell
# 2. Build a corrective manifest from the approved / re-shot rows,
#    then re-enrol just those students
docker compose run --rm enrollment enroll.py `
  --mode incremental `
  --input /input/review_cleared.csv `
  --output /output/faiss_bundle `
  --gpu --compile-edge --target 2026/CSE/A
```

The queue file is **truncated at the start of every run** (opened in `"w"`
mode) — copy it out before re-running if you need the history. The end-of-run
console line `[EAP] Manual review required : <path>  (<N> students)` is the
signal that rows exist. In the verified 360-student run, 23 of 360 students
landed here.

### Runbook 8 — Run drift healing

Always dry-run first. Note that without `--auto-heal` the healer is read-only
regardless of `--dry-run`.

```powershell
# 1. Dry run — report only
docker compose run --rm --entrypoint python enrollment -m hub.drift_healer --target 2026/CSE/A --dry-run

# 2. Read the report
docker compose run --rm --entrypoint ls enrollment -l /output/faiss_bundle/healing_reports

# 3. If the findings look right, heal for real
docker compose run --rm --entrypoint python enrollment -m hub.drift_healer --target 2026/CSE/A --auto-heal --report-dir /output/faiss_bundle/healing_reports

# 4. Recompile and redeploy — deactivations only reach the edge via a new bundle
docker compose run --rm enrollment compile_edge.py --target 2026/CSE/A --output /output/faiss_bundle/edge_bundle/2026_CSE_A
```

Read the printed summary: `Students analysed`, `Healthy`, `Drifted embeddings`,
`Deactivated`, `Flagged for re-enroll`, `Skipped (too few)`. Students flagged for
re-enrolment (outlier ratio above `--max-drift-ratio`, default `0.40`) need a
fresh photo — feed them through Runbook 5. `--target ALL` sweeps every section.
Loosen or tighten detection with `--eps` (default `0.30` cosine distance, i.e.
similarity above 0.70) and `--min-samples` (default `3`).

### Runbook 9 — Rebuild after a non-mounted code change

Use this after editing `requirements.txt`, anything under `docker/`, or adding a
top-level script that is not one of the four mounted ones.

```powershell
# 1. Rebuild just the enrollment image
docker compose build enrollment

# 2. If a dependency changed and the cache is lying to you, force clean layers
docker compose build --no-cache enrollment

# 3. Rebuild the always-on services too if their Dockerfiles changed, then recreate
docker compose build
docker compose up -d --force-recreate hub-db model-cache edge-api monitoring

# 4. Re-verify GPU and providers (section 2), then run the test suite in the image
docker compose run --rm --entrypoint python enrollment -m pytest /app/tests -q
```

Expected suite result: **277 passing, 1 skipped**; `ruff` is clean. See
[`11-testing-and-verification.md`](11-testing-and-verification.md).

Editing `pipeline/`, `utils/`, `hub/`, `edge/`, `tests/`, `enroll.py`,
`compile_edge.py`, `build_manifests.py` or `benchmark_enrollment.py` needs
**none** of this — the next `docker compose run` picks the change up.

---

## 6. Troubleshooting

### 6.1 `Requested pipeline stage(s) failed to initialize: …`

**Symptom.** The run aborts with
`Requested pipeline stage(s) failed to initialize: <names>. Enrolling now would
silently produce a reduced augmentation set. Fix the stage(s), disable them in
config, or re-run with --allow-degraded to accept the reduced quality
deliberately.`

**Cause.** A stage the config asked for did not come up. MediaPipe pose
synthesis, the CVLFace secondary validator and the classroom compositor each
disable themselves on error and would otherwise let enrolment continue,
producing bundles that look healthy but were built from a fraction of the
intended augmentation set. The gate exists to stop exactly that.

**Fix — pick one deliberately:**

1. **Fix the stage.** Read the named stage and §6.2 below; MediaPipe is the
   usual culprit.
2. **Disable it in config.** Set the relevant `enabled: false` in
   `config/eap_config.yaml`, or pass `--no-tier2` for pose synthesis. For
   reference, `restoration.enabled: false` and `compositor.enabled: false` are
   already the shipped defaults — restoration needs a working CodeFormer arch
   import, and the compositor needs operator-supplied classroom photographs in
   `assets/classroom_refs/`. Turning either on without satisfying its
   prerequisite is the fastest way to trip this gate.
3. **Accept it.** Re-run with `--allow-degraded`. The run then logs
   `PROCEEDING DEGRADED — requested stages are INACTIVE: …` and continues.
   Bundles built this way are not comparable to full-pipeline bundles; record
   that fact wherever you track bundle provenance.

A clean run logs `Stage activation OK — all requested stages active: …`.

### 6.2 MediaPipe `libGLESv2.so.2: cannot open shared object file`

**Symptom.** MediaPipe's `FaceLandmarker` raises at construction with
`libGLESv2.so.2: cannot open shared object file: No such file or directory`.

**Cause.** The `libgles2` package is missing from the image. MediaPipe
`dlopen()`s that library when the landmarker is built. Without it, **Tier-2 pose
synthesis and the quality guardrail silently disable themselves** while
enrolment still reports success on a reduced variant set — historically the
worst failure mode in this pipeline, because nothing in the output says the
bundle is degraded.

**Fix.** `docker/Dockerfile.enrollment` and `docker/Dockerfile.base` both
install `libgles2` (alongside `libgl1`, `libegl1`, `libopengl0`, `libglib2.0-0`
and `libgomp1`). If you hit this, you are running a stale image — rebuild
(Runbook 9). Verify:

```powershell
docker compose run --rm --entrypoint sh enrollment -c "ldconfig -p | grep -i glesv2"
```

The stage-activation gate (§6.1) now converts this from a silent degradation
into a hard abort, which is why the two symptoms usually appear together.

### 6.3 `unknown flag: --gpus` on `docker compose run`

**Symptom.** `docker compose run --gpus all enrollment enroll.py …` fails with
`unknown flag: --gpus`.

**Cause.** `docker compose run` does not implement `--gpus`. That flag belongs
to `docker run`, a different command.

**Fix.** Drop the flag. GPU access is already declared in `docker-compose.yml`
under `deploy.resources.reservations.devices` for `enrollment` and
`model-cache`. Verify it with the three commands in §2. If the GPU genuinely is
not reaching the container, the problem is the NVIDIA Container Toolkit on the
host, not the Compose command line.

### 6.4 `--mode incremental` exits 2 demanding a compile-edge choice

**Symptom.** Exit code 2 and:

```
--mode incremental never produces a deployable edge bundle: its output contains
ONLY the newly-added students, so deploying it would erase recognition for every
already-enrolled student.
  Choose one explicitly:
    --compile-edge --target <YEAR/BRANCH/SECTION>   build the deployable bundle from the Hub DB after enrolling (recommended)
    --no-compile-edge                               enrol only; you must later run: python compile_edge.py --target <YEAR/BRANCH/SECTION> --output <dir>
```

**Cause.** Deliberate. `--compile-edge` defaults to `None`, so the parser can
tell "the operator did not decide" apart from "the operator explicitly opted
out". Silently auto-enabling compilation would fail late and confusingly when
`DATABASE_URL` or `--target` was missing, and would quietly write to a directory
nobody asked for. Forcing the choice up front means nobody walks away holding a
partial bundle without having read the words "not deployable".

**Fix.** Add `--compile-edge --target 2026/CSE/A` (recommended) or
`--no-compile-edge` and compile later with `compile_edge.py`. See Runbook 3.

### 6.5 `Input CSV not found` under Git Bash

**Symptom.** In a Git-Bash / MSYS shell:

```
docker compose run --rm enrollment enroll.py --input /input/students_test.csv --output /output/faiss_bundle
[ERROR] Input CSV not found: C:/Program Files/Git/input/students_test.csv
```

**Cause.** MSYS path conversion. Git Bash rewrites any argument that looks like
a Unix absolute path into a Windows path before `docker` ever sees it, so
`/input/...` becomes `C:/Program Files/Git/input/...`.

**Fix — either:**

```powershell
# Preferred on Windows: run from PowerShell, where no rewriting happens
docker compose run --rm enrollment enroll.py --input /input/students_test.csv --output /output/faiss_bundle
```

```bash
# Or disable the rewriting for that one command in Git Bash
MSYS_NO_PATHCONV=1 docker compose run --rm enrollment enroll.py --input /input/students_test.csv --output /output/faiss_bundle
```

Every container-side path in this document (`/input/…`, `/output/faiss_bundle`,
`/config/…`, `/app/…`) is subject to this, not just `--input`.

### 6.6 `albumentations` blocks on an import-time PyPI check

**Symptom.** On an airgapped or firewalled network, every run stalls before any
work starts, with no log output.

**Cause.** `albumentations` contacts PyPI on import to check for a newer
version. Where outbound HTTPS is blackholed, that call blocks until it times
out, delaying every run.

**Fix.** Set `NO_ALBUMENTATIONS_UPDATE=1`. It is already baked into
`docker/Dockerfile.enrollment` and `docker/Dockerfile.base`, so a current image
is unaffected — if you see this, you are on a stale image (rebuild, Runbook 9)
or running `enroll.py` directly on the host, where you should export it
yourself:

```powershell
$env:NO_ALBUMENTATIONS_UPDATE = "1"
python enroll.py --input .\input\students_test.csv --output .\faiss_bundle\
```

### 6.7 ONNX Runtime shape warning — benign

**Symptom.**

```
Expected shape from model of {1,512} does not match actual shape of {N,512}
```

**Cause.** The exported ONNX graph declares a **static** output batch dimension
of 1, while the pipeline feeds batches (`pipeline.batch_chunk_size`, default 4,
plus the GPU batch-validate path). ONNX Runtime notices the declared shape does
not match the produced shape and warns.

**Fix.** None needed — the warning is benign, the outputs are correct, and
embeddings from batched inference match single-image inference. Suppress the
noise with `--log-level WARNING` if it clutters the run log. Do not "fix" it by
dropping the batch size to 1; that costs throughput for nothing.

---

## 7. Quick reference

```powershell
# Stack
docker compose up -d hub-db model-cache edge-api monitoring
docker compose ps
docker compose logs -f enrollment
docker compose down                # stop; named volumes survive
docker compose down -v             # DESTROYS hub-db-data and every bundle

# GPU check
docker compose run --rm --entrypoint nvidia-smi enrollment -L

# Full enrolment
docker compose run --rm enrollment enroll.py --mode full --input /input/cohort.csv --output /output/faiss_bundle --gpu --profile

# Compile a deployable bundle
docker compose run --rm enrollment compile_edge.py --target 2026/CSE/A --output /output/faiss_bundle/edge_bundle/2026_CSE_A

# Tests
docker compose run --rm --entrypoint python enrollment -m pytest /app/tests -q
```

`docker compose down -v` removes `hub-db-data` and `faiss-bundles` — the entire
enrolment record and every compiled bundle. Use plain `docker compose down`
unless you intend a full reset.
