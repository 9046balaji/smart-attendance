# SmartClass — Engineering Report

A record of the work done across this engagement: what was built, what was found
broken, how each defect was diagnosed, and what was verified afterwards.

**Scope:** frontend design system and demo data · a site-wide blank-page outage ·
backend RBAC · WebSockets and nginx · Docker and Compose · CI/CD workflows ·
ignore files · memory and model lifecycle · build performance.

**Change footprint:** 113 tracked files changed (+4,621 / −1,601), plus ~37 new
files (design system, demo data layer, component library, verifier scripts, and
two new backend core modules).

Every number in this report was measured on the running stack, not estimated.
Where a fix changed behaviour, the before/after is shown.

---

## Table of contents

1. [Frontend: design system and demo data](#1-frontend-design-system-and-demo-data)
2. [The blank-page outage](#2-the-blank-page-outage)
3. [Backend: RBAC and API contract](#3-backend-rbac-and-api-contract)
4. [WebSockets and nginx](#4-websockets-and-nginx)
5. [Docker and Compose](#5-docker-and-compose)
6. [CI/CD workflows](#6-cicd-workflows)
7. [Ignore files](#7-ignore-files-gitignore--dockerignore)
8. [Memory and model lifecycle](#8-memory-and-model-lifecycle)
9. [Build performance](#9-build-performance)
10. [Automatic enrollment startup](#10-automatic-enrollment-startup)
11. [Mistakes made and corrected](#11-mistakes-made-and-corrected-during-this-work)
12. [Verification summary](#12-verification-summary)
13. [Known open items](#13-known-open-items)

---

## 1. Frontend: design system and demo data

### What was built

**Design tokens** — `frontend/src/styles/tokens.css` became the single source for
colour, type scale, spacing, radius, elevation, a four-tier motion system, and an
icon scale with a hard ceiling (14 / 16 / 20 / 24 / 32px). This addressed the
original complaint that oversized icons dominated nearly every screen.

Theming is three-state, which matters for correctness: an explicit choice stamps
`data-theme` on the root, while the default "system" setting stamps nothing and
resolves through `prefers-color-scheme`. `frontend/src/utils/theme.ts` writes
**both** the `.dark` class and the `data-theme` attribute, so Tailwind's variants
and the token layer can never disagree about which theme is active.

**Component library** — `PageShell`, `StatStrip`, `MetricCard`, `StateBlock`,
`StatusPill`, `DataTable` (virtualised), `DetailPanel`, `CommandPalette`,
`Sparkline`, `FilterBar` (URL-synced), plus a shared navigation config of 32
entries across 7 domain groups used by both the sidebar and the command palette.

**Demo data layer** — `frontend/src/mocks/`, built on MSW with a seeded
deterministic RNG (mulberry32) and a frozen clock, so the same seed always yields
the same dataset:

| entity | volume |
|---|---|
| students | 2,558 |
| faculty | 180 |
| sections | 48 |
| timetable slots | 1,728 |
| sessions | 25,920 |
| recognition events | 8,000 |
| devices | 64 |
| audit entries | 12,000 |
| OD requests | 640 |
| grievances | 85 (12 SLA-breached) |

**3D / visual work** — React Three Fiber scenes (`FleetScene`, `ClassroomScene`)
behind a capability gate, an extruded attendance heatmap, and CSS 3D tilt
surfaces.

### Problems found and fixed

**`size-icon-*` emitted zero CSS.** The icon scale was defined under
`theme.extend.width` and `theme.extend.height`, but Tailwind's `size-*` utility
reads `theme.size`. The config compiled, typecheck passed, lint passed, and the
build was green — while **every icon in every new component was unsized**. Fixed
by adding `theme.extend.size`, and a `verify-styles.ts` guard was written so the
class of bug cannot recur silently.

**Skewed at-risk cohort.** The generator drew attendance from `gaussian(81, 9)`
and *then* additionally forced a low tail, double-counting and producing a 30.6%
at-risk cohort against an intended 18%. Rewritten to assign bands first (6%
detained, 12% at risk, 82% `gaussian(86, 6, 75, 99.5)`).

**React Fast Refresh broken in several modules.** A module that exports both a
component and plain helpers breaks HMR. Helpers were extracted to
`utils/statusTone.ts`, `hooks/useFilterValues.ts`, and `utils/seating.ts`.

**Unguarded `window` access** in `mocks/state.ts` — added an SSR guard.

**R3F v9 requires React ≥ 19**; this project is on 18.3.1. Pinned
`@react-three/fiber` 8.18 with `three` 0.169 rather than force-upgrade React or
paper over it with `--legacy-peer-deps`.

### Verification tooling written

`verify-demo-data.ts` (30 checks), `verify-handlers.ts` (35 checks),
`verify-navigation.ts`, `verify-styles.ts`, `codemod-icon-scale.ts`, plus
Playwright suites: `visual-smoke`, `route-audit`, `role-audit`, `viewer-403`.

---

## 2. The blank-page outage

### Symptom

Many pages across admin, staff and super-admin rendered nothing — no content, no
error — while the server returned `200 OK`.

### Root cause

Two faults compounding:

1. **`/faculty-workload` threw React error #31** ("Objects are not valid as a
   React child"). The TypeScript type declared `subjects: string[]`, but the API
   returned objects (`{subject_code, name}`). The type was wrong, so the compiler
   never flagged it.
2. **A single app-wide `ErrorBoundary` with no reset.** One thrown component took
   down the entire shell, and because the boundary never reset on navigation, it
   stayed down. Every subsequent route looked blank — including routes that were
   perfectly healthy.

That is why the logs showed `200 OK`: the server was fine; the client had
destroyed itself.

### Fix

- `subjectLabels()` coerces `Array<string | {subject_code?, code?, name?}>`.
- `ErrorBoundary` gained a `resetKey` (clears on navigation via
  `componentDidUpdate`) and a `variant: 'page' | 'inline'`.
- The boundary was re-scoped to the route outlet
  (`<ErrorBoundary variant="inline" resetKey={location.pathname}>`), so a failing
  page can no longer take the shell with it.

**Verified:** 4 roles × 32 routes → **0 blank, 0 shell-destroyed**.

---

## 3. Backend: RBAC and API contract

Several pages 403'd because the frontend and backend disagreed on which roles may
call which endpoint. Endpoints widened where the data genuinely is
non-sensitive:

| endpoint | change |
|---|---|
| `/api/v1/devices` | + viewer |
| `/api/v1/students/stats` | + faculty, + viewer (aggregate counts only) |
| `/api/v1/attendance/alerts` | + viewer |
| `/naac`, `/naac/export` | + viewer |

**Two endpoints were deliberately *not* widened**, and the frontend was narrowed
to match instead:

- **`/api/v1/students`** returns name, phone, email and guardian contact. Viewer
  must not receive student PII, so `canRequestStudentRows(role)` returns false
  for viewer and the loader skips the call. Client-side masking was rejected as a
  control — the PII would already have crossed the wire.
- **`/auth/users`** is documented superadmin-only. `'users'` was removed from
  admin's page list rather than opening the API.

Widening API access for a role is a security decision; it was surfaced rather
than done silently.

---

## 4. WebSockets and nginx

### WebSocket handshake always 404'd

Live attendance updates had **never** worked under Docker. The generic `/api/`
nginx location lacked `proxy_http_version 1.1` and the `Upgrade`/`Connection`
headers, so nginx proxied as HTTP/1.0 and stripped the hop-by-hop headers. The
handshake reached FastAPI as an ordinary `GET`, which
`@router.websocket(...)` does not match:

```
"GET /api/v1/ws/attendance HTTP/1.0" 404 Not Found
```

Fixed with a dedicated `/api/v1/ws/` location carrying the upgrade headers and
long read/send timeouts, placed **before** the generic `/api/` block.

### Asyncio task leaks, exposed by the above fix

Once the handshake worked, 8 errors and 16 tracebacks appeared. Three distinct
bugs:

1. `heartbeat()` did not catch `WebSocketDisconnect`.
2. `listener_task` and `heartbeat_task` were never cancelled — **two tasks leaked
   per connection**.
3. The Redis pubsub was never closed.

All three fixed; cancellation now uses
`asyncio.gather(*pending, return_exceptions=True)`.

### Every API request 502'd after an API restart

`proxy_pass http://api:8000` resolves the hostname **once**, at config load, and
caches that IP forever. Docker assigns a new IP on restart, so `docker restart
sc_api` left nginx talking to an address nothing was listening on — the entire
site down, with a perfectly healthy API behind it.

Fixed with Docker's embedded DNS and a variable upstream, which forces
re-resolution per request:

```nginx
resolver 127.0.0.11 valid=10s ipv6=off;
set $api api:8000;
proxy_pass http://$api$request_uri;   # $request_uri required with a variable
```

An API restart now self-heals within the 10s TTL.

---

## 5. Docker and Compose

### Build context: 2.2 GB of waste

The root `.dockerignore` excluded `models/` and `data/` but missed
`smartclass_enrollment_augmentation/` (1.8 GB) and `smartclass/` (364 MB).
Neither Dockerfile copies them, yet every `api` and `edge` build uploaded them to
the daemon.

| context | before | after |
|---|---|---|
| api | ~2.2 GB | **48 KB** |
| edge | ~2.2 GB | **1.6 MB** |
| prometheus | ~2.2 GB | **26 KB** |

### Secrets with published defaults

```yaml
JWT_SECRET_KEY:    ${JWT_SECRET_KEY:-default_development_secret_key_32_bytes_long}
POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-sc_password}
CORS_ORIGINS:      ${CORS_ORIGINS:-["*"]}
```

A stack brought up without `.env` signed JWTs with a secret **committed to this
repository** — anyone could forge a superadmin token. Wildcard CORS with
credentials additionally lets any site drive the API as a signed-in user.

All converted to fail-fast `${VAR:?message}` across `docker-compose.yml`,
`docker-compose.integrated.yml` and both EAP compose files. `DATABASE_URL` had
`sc_password` baked into its default, which would have silently disagreed with
the now-required password; it derives from the same `POSTGRES_*` variables.

Verified both directions: resolves with `.env`, and without it fails with
`required variable JWT_SECRET_KEY is missing a value: set JWT_SECRET_KEY in .env`.

### A healthcheck that could not fail

```yaml
test: ["CMD-SHELL", "python -c \"import sys; sys.exit(0)\""]
```

`sc_api_worker` reported **healthy unconditionally** — a dead Redis consumer was
indistinguishable from a live one. Replaced with a check that actually opens the
Redis connection the consumer depends on. Same defect fixed in
`docker-compose.integrated.yml`.

### The API image could not start

`services/Dockerfile.prod` never copied `src/`, but `app/main.py` imports
`langgraph_router` → `app.ai.agents` → `from src.core.edge_daemon import ...` at
module level. Proven, not assumed:

```
$ docker run --rm smartclass/api:latest -c "import app.main"
ModuleNotFoundError: No module named 'src'
```

It only appeared to work because Compose bind-mounts `./src`. **The image CI
builds and pushes to GHCR could never start on another machine** — and the
existing smoke test would not have caught it. Added the `COPY` (1.9 MB of pure
Python); the image is now self-contained at 281 MB against an 800 MB budget.

### Dead `.dockerignore` files

`services/.dockerignore` and `smartclass_enrollment_augmentation/docker/.dockerignore`
are **never read** — Docker only honours the file at the root of the build
context, and both builds use a different root. The second is actively dangerous
if ever moved up a level: it excludes `docker/`, `Dockerfile*` and `lib/`. Both
annotated rather than deleted.

### A near-miss worth recording

The frontend spreadsheets and CSVs looked like PII that should be excluded from
the build context. Checking first showed they are **build inputs** —
`studentAcademicLoader.ts` imports `attandance/*.xlsx?url`, `dataLoader.ts`
imports `enrollment_*.csv?raw`. Excluding them would have broken the image build
with unresolved imports. They were kept, with the reason documented in the file.

---

## 6. CI/CD workflows

### Gates that could not fail

`ruff`, `bandit`, `mypy` and `eslint` all ended in `|| true`. Each was measured
against the tree **before** changing behaviour, so enforcement would not break
the build on day one:

| tool | measured | action |
|---|---|---|
| ruff | exit 0, clean | now a real gate — costs nothing today |
| bandit | exit 1 from 7 MEDIUM + 2 LOW, **0 HIGH** | gates on HIGH only |
| mypy | exit 2 from a *config* error, not type errors | fixed with `--explicit-package-bases`, kept advisory but visible |
| eslint | 856 warnings, **0 errors**, exit 0 | now a real gate; warnings stay non-blocking |

`reusable-security.yml` already carried a comment reading *"bandit must gate CI —
remove || true"*, so this matched existing intent.

### Other CI defects

- **Codecov upload never ran.** Two bugs: a step's own `env:` is not in scope for
  that step's `if:`, and codecov-action v5 renamed `file` → `files`. Both fixed;
  the token moved to job level.
- **`max_size_mb` was declared but never read** — no image size check existed.
  Now enforced: edge 225/2000, api 281/800, frontend 21/100 MB.
- **Trivy SARIF was written then discarded** — scans reported to nobody. Now
  uploaded to GitHub Code Scanning.
- **Mutable action refs** (`@master`, `@main`) pinned to `aquasecurity/trivy-action@v0.36.0`
  and `trufflesecurity/trufflehog@v3.97.1`.
- **7 workflows had no `permissions:`** — added least-privilege `contents: read`.
- **Container smoke test could not fail.** `docker inspect` alone only proves an
  image exists locally. Now asserts a non-null `ENTRYPOINT`/`CMD`.

All 12 workflow files plus `dependabot.yml` parse cleanly.

---

## 7. Ignore files (`.gitignore` / `.dockerignore`)

The worst finding of the infrastructure review, and entirely invisible day to
day.

Git's ignore matching is **case-insensitive on Windows and macOS**. The virtualenv
block used `**/Lib/`, `**/Scripts/`, `**/bin/`, `**/ENV/` — which therefore matched
*any* `lib/`, `scripts/`, `bin/`, `env/` anywhere in the tree:

| silently untracked | contents |
|---|---|
| `frontend/scripts/` | all 5 verifier scripts + `check-hardcoded-endpoints.js` |
| `services/scripts/` | `seed_demo_data.py`, `seed_vfstr_data.py` |
| `scripts/` (root) | `dpdp_purge.py`, `e2e_test_orchestrator.py`, + 4 more |
| `frontend/src/scripts/` | `parseTimetableFile.ts` |

`frontend/.gitignore` also had a bare `scripts`, and `package.json` invokes that
directory for `verify:demo-data` and `lint:endpoints` — so **on a fresh clone
those npm scripts failed with ENOENT**. Its bare `data` rule also matched
`src/data`, which survived only because those files predate the rule.

Ignoring the venv directory already covers everything inside it, so the
`bin`/`Lib`/`Scripts` entries were both redundant and harmful. They were removed;
`env`/`ENV`, `lib`, `lib64` and `migrations` were anchored to the repo root
(ignoring migrations is especially dangerous — they are source, and a deployment
cannot reproduce the schema without them).

Verified in both directions afterwards: those paths track now, and `.venv/`,
`node_modules`, `.env`, `*.pyc` and `frontend/data.csv` still do not. `/bin/`,
`/scratch/` and `/logs*.txt` were added explicitly so previously-masked local
junk stays out.

---

## 8. Memory and model lifecycle

### `sc_api` was at 96% of its memory limit

```
sc_api   1.924 GiB / 2 GiB   96.19%
```

One request from an OOM kill. The lifespan called `preload_models()`
unconditionally and uvicorn runs `--workers 4`, so each worker built its own ONNX
sessions. The logs said so plainly — `ML models loaded for enrollment pipeline`
appeared **four times**.

Measured in the container:

```
 11.7 MB  bare
142.3 MB  after imports (cv2 / onnxruntime / faiss / pandas)
617.1 MB  after preload_models()
```

**475 MB per worker.** The model files are only 177 MB on disk; the remainder is
the ONNX Runtime CPU arena plus `ORT_ENABLE_ALL` graph optimisation. × 4 workers
≈ 1.9 GB, held permanently for a model that only fires when an admin uploads an
enrollment photo.

### Fix: a model registry with idle eviction

New `services/app/core/model_registry.py` — models load on first use and are
freed after `MODEL_IDLE_TTL_SECONDS` (default 600s) of inactivity. A background
reaper handles eviction; `acquire()` pins an entry so it cannot be freed
mid-request.

The critical detail: freeing a Python object does **not** return RSS, because
glibc keeps freed arenas mapped. The registry calls `malloc_trim(0)`. Proven end
to end:

```
 79.9 MB  before
513.9 MB  loaded
123.8 MB  after evict        <- 390 MB actually returned to the OS
576.5 MB  reloaded on demand -> SCRFDDetector / InsightFaceRecognizer
```

Reaper semantics were tested separately: a pinned entry survived 4s past its 2s
TTL and was evicted 4s after release.

`PRELOAD_ENROLLMENT_MODELS` (default **off**) keeps the warm-start option, and
the event loop is still protected — both enrollment entry points load via
`asyncio.to_thread`.

### Deferred imports

New `services/app/core/lazy.py` provides proxies that import on first attribute
access, leaving call sites unchanged. Applied to `enrollment.py`,
`face_augmentation.py`, `section_faiss.py`, `face_processor.py` and
`smartclass_common`; report modules were deferred at the **router** boundary
instead.

Two findings that only tracing — not reading — would have revealed:

1. **`smartclass_common/__init__.py`** re-exports `FAISSIndex`, so *any* import
   from that package (including `api_client`, which the agent tools import at
   startup) dragged faiss in.
2. **A type annotation defeated the entire effort.** `def _save_faiss_index(index:
   faiss.Index)` evaluates `faiss.Index` when the `def` executes, resolving the
   lazy proxy at import time. Quoting the annotation was the fix.

| | before | after |
|---|---|---|
| `import app.main` | 219.7 MB, 4.3s | **157.8 MB, 2.5s** |
| heavy libs at startup | cv2, faiss, pandas, openpyxl, PIL | **none** |
| `sc_api` memory | 1.924 GiB (96.19%) | **~584 MiB (28.5%)** |

### Models on disk

Of the 20 files in `models/` (2.0 GB), ten totalling **~1.2 GB** have no code
reference anywhere in the repository — only mentions in `models/README.md` and
audit markdown:

| file | size | note |
|---|---|---|
| `inswapper_128.onnx` | 554 MB | **face-swap / deepfake model** |
| `model.safetensors` | 460 MB | used only by the EAP sub-project |
| `1k3d68.onnx` | 143 MB | insightface 3D landmarks |
| 7 others | ~18 MB | |

**None were deleted** — they are gitignored, so they exist only on this machine
and are unrecoverable. Two are worth attention: a half-gigabyte deepfake model in
an attendance system's model directory invites questions, and `model.safetensors`
belongs to the EAP sub-project yet sits in the root `models/` that is
bind-mounted into both `sc_api` and `sc_edge`.

### The adaface bug

`face_processor.py` had three defects in one constructor:

- Default was `models/adaface_ir_18.onnx` — **no such file**. The shipped file is
  `adaface_ir_18.pt` (PyTorch), and the image has no torch.
- Both defaults were **relative paths**, resolving against the process working
  directory.
- `EmbeddingExtractor.__init__` did `if os.path.exists(path): self._load_model()`,
  so a missing file left `session = None` and surfaced much later as an opaque
  `"Model not loaded"`.

Now defaults to `w600k_r50.onnx` (the recognizer enrollment and the edge already
use, so embeddings are mutually comparable), resolved absolutely, loading on
first `extract()` and raising `FileNotFoundError` naming the path.

`ExtractEmbeddingTool` had the same class of problem — it pinned an ONNX session
on the tool instance for the life of the worker, with a CWD-relative path and a
swallowed load error. Now registry-backed with a 300s idle TTL.

### Where the pattern deliberately does not apply

Checked rather than mechanically applied:

- **EAP enrollment** is a one-shot batch job; every model it loads is used per
  student and the process exits when done. Idle eviction would destroy throughput.
  Its heavy stages (tier-2, 3DDFA, restoration, compositor) are already
  config-gated.
- **EAP `edge-api` / `monitoring`** are long-running but load no models at all.
- **`model-cache`** loads nothing — despite the name it only lists files.
- **Edge** deliberately keeps its two models warm; that is its function.

---

## 9. Build performance

### Source maps shipped to production

`vite.config.ts` had `sourcemap: true` unconditionally. That meant 124 `.map`
files — roughly half of the 16 MB served by nginx — and published the complete
original TypeScript, comments included, to anyone opening devtools on the
deployed site.

Now `sourcemap: mode !== 'production'` (the config was converted to function form
so `mode` is in scope).

| | before | after |
|---|---|---|
| served assets | 15.9 MB (124 `.map`) | **4.9 MB (0)** |
| `vite build` | 27.7s | **2.6s** |
| frontend image | 23 MB | 21 MB |

### pip re-downloading everything on every build

Three EAP Dockerfiles ran `pip install --no-cache-dir` with **no BuildKit cache
mount**, so every rebuild re-fetched the full dependency set over the network:

| file | re-downloaded each build |
|---|---|
| `Dockerfile.base` | full GPU set — torch, transformers, mediapipe |
| `Dockerfile.enrollment.ci` | full CI dependency set |
| `Dockerfile.restoration` | **~2.5 GB CUDA torch wheel** |

`--no-cache-dir` existed to keep pip's cache out of the image layer; a cache
mount achieves that *and* persists downloads between builds, so the flag is now
redundant. Proof the shared cache is real, from `docker buildx du`:

```
cached mount /root/.cache/pip ... 2.463GB   id "//root/.cache/pip"
```

A **continuation-aware** audit script now checks all 18 Dockerfiles. This
mattered: a naive line-based grep reported six false positives, because it only
looked one line back and missed mounts declared on the `RUN` line of a multi-line
install. Result: every `pip install` is behind a cache mount, except one copy
under `backup/docs/` that is not a live build.

Incremental builds after these changes: **api 5–6s, frontend 5s.**

---

## 10. Automatic enrollment startup

`docker compose up` in the EAP project started a full enrollment run — loading
every model and building a FAISS bundle unattended. **Three independent
triggers**, all fixed:

1. **Missing compose profile.** The service was commented "On-demand, batch
   processing" but had no `profiles:` key, and Compose starts every service
   without one. Added `profiles: ["enroll"]`. This also excludes the **10.9 GB**
   image from `docker compose build` and `up --build`.

2. **The default command ran a real job.**
   `command: ["enroll.py", "--input", "/input/students_test.csv", ..., "--gpu"]`
   meant anything that started the container immediately ran an enrollment
   against a **test fixture**, with `--gpu` hardcoded. Now `["enroll.py", "--help"]`.
   *This changes behaviour*: real runs must pass their own arguments.

3. **`enroll.py` loaded the pipeline before reading argv.** The orchestrator was
   imported at module scope, pulling torch, CodeFormer and MediaPipe **before
   argparse ran** — so `--help` or a typo'd flag paid the full cost. Moved into
   `main()` after validation, with scoping verified via AST (import at line 396
   precedes both uses at 595 and 971 on every path).

Verified: plain `up` now starts `hub-db`, `model-cache`, `edge-api`, `monitoring`
only; `docker compose up enrollment` and `run --rm enrollment` still work.

---

## 11. Mistakes made and corrected during this work

Recorded because they shaped the verification approach.

| mistake | how it surfaced | correction |
|---|---|---|
| Overwrote `MetricCard` without checking consumers | broke ~40 call sites across 11 files | added a `LegacyMetricCardProps` compat layer |
| Claimed a bundle budget of ≤180 KB gzipped | actual was 215 KB | re-baselined to ≤220 KB and documented why |
| Reported `Devices.tsx` migrated when an edit had silently failed | re-inspection | fixed with correct text in two smaller edits |
| Wrote `except (CancelledError, Exception)` | would swallow shutdown cancellation | replaced with `asyncio.gather(..., return_exceptions=True)` |
| Guessed action tags `@0.28.0` / `@v3.82.6` | flagged by IDE — neither exists | queried the GitHub API for real tags |
| Used `secrets` in a step-level `if` | flagged by IDE — unavailable there | moved to job-level `env` |
| `verify-styles.ts` reported 8 false positives | Tailwind escapes variants (`hover\:bg-...`) | fixed the checker, not the config |
| `lazy_callable` added to report modules | bought nothing — those files build style constants at module scope | reverted; deferred at the router boundary instead |
| Model path via `parents[4]` | correct on host, wrong in image (drops `services/`) | switched to an upward search |
| Upward search for a `models` dir | matched `app/models`, the **SQLAlchemy ORM package** | now requires the directory to contain `*.onnx` |
| Treated a transient Docker DNS failure as a real fault | later retest succeeded | labelled as transient |

The recurring lesson: **measure after each change rather than trusting the edit.**
The `size-icon-*` bug, the faiss type-annotation leak, and the ORM-package path
collision were all invisible to typecheck, lint and build.

---

## 12. Verification summary

Final state, all measured:

| check | result |
|---|---|
| Playwright e2e | 11 passed, 6 skipped |
| Route × role audit | 4 roles × 32 routes — 0 blank, 0 shell-destroyed |
| Frontend verifiers | demo-data, handlers, navigation, styles — all pass |
| TypeScript | clean |
| ESLint | 0 errors (856 warnings, non-blocking) |
| Containers | 7/7 healthy |
| Heavy libs at API startup | none |
| Models resident until requested | none |
| Compose files | 4/4 valid; fail-fast confirmed without `.env` |
| Workflows | 12 + dependabot parse |
| Modified Dockerfiles | pass `docker build --check`, 0 warnings |
| WebSocket console errors | 0 |

Image sizes against CI budgets: **api 281/800 · edge 225/2000 · frontend 21/100 MB.**

---

## 13. Known open items

Not defects introduced here — outstanding work and decisions that belong to you.

**Security / privacy**

- **CRITICAL — the student roster is published to the internet, and it doubles as
  a password list.** `src/dataLoader.ts` imports `enrollment_2023/2024/2025.csv`
  with Vite's `?raw`, which inlines all three verbatim into a JavaScript chunk.
  That chunk is a static asset served by nginx with no authentication.

  Reproduced against the running stack, with no token, cookie or session:

  ```
  GET /assets/dataLoader-BHfCjbwL.js  →  200, 931,494 bytes
  student records returned: 7,729
  fields: student_id, name, roll_number, branch, year, section, dob, photo_path
  ```

  The severity is not just disclosure. The student portal authenticates on
  **roll number + date of birth** (`Login.tsx`, `StudentFormValues = {
  rollNumber, dob }`), and this file contains both columns for every student. One
  unauthenticated GET is therefore a working credential list for the entire
  student body — name, DOB and roll number together are also directly
  identifying personal data for ~7,700 minors and young adults.

  It is not fixable by narrowing a role: the data never passes through the API at
  all. `loadHierarchy()` has exactly two consumers — `pages/admin/StudentHierarchy.tsx`
  and `pages/common/Attendance.tsx` — so the fix is to drop the three `?raw`
  imports and have those two pages read the roster from an authenticated
  endpoint. **Left for your decision because it changes where those two pages get
  their data; nothing else depends on it.** Until then, treat the deployed bundle
  as public.

- ~~4 MEDIUM bandit findings~~ **Fixed.** All were in
  `smartclass_enrollment_augmentation`, which the CI bandit gate never scanned —
  the gate covered `src services edge smartclass_common` only, so it reported
  clean while the highest-risk code in the repo went unexamined. That directory
  is now in the gate (`backup/` excluded, being retired scripts).
  - **B615, unpinned Hugging Face downloads.** Six third-party model repos were
    fetched at branch tip, so a fresh checkout got whatever the repo owner had
    pushed that day — for a biometric system, swapped weights change who the
    recogniser matches. All six are pinned to explicit commit SHAs, fetched from
    the HF API rather than invented. `download_models.py` refuses to download an
    entry with no pin. Worst case was `cvlface_validator.py`, which combined an
    unpinned revision with `trust_remote_code=True`: that executes the repo
    owner's current Python inside the enrolment pipeline.
  - **B614, unsafe `torch.load`.** Both call sites used `weights_only=False`,
    which unpickles and therefore executes code embedded in a downloaded
    checkpoint. Now routed through `_load_checkpoint()`, which tries
    `weights_only=True` first and warns loudly if it has to fall back.
  - **B310, unrestricted `urlopen`.** `download_file()` now rejects any
    non-HTTPS URL; the `tier2_pose.py` site is a hardcoded constant and is
    annotated as such.

- ~~The frontend nginx stage runs as root~~ **Fixed.** The master process ran as
  root for no reason: the only listener is port 3000 and the container serves
  static files it never writes. `Dockerfile.prod` now drops the `user` directive,
  moves the pid file to `/tmp`, chowns the cache and html paths, and sets
  `USER nginx`. Verified in a running container — master and all 16 workers are
  uid 101, `/` returns 200, healthcheck healthy, no startup warnings.

- **MSW's service worker was being served from production.** The mock *code* was
  correctly kept out of the bundle by a dynamic import behind `VITE_DEMO_MODE`,
  but `public/mockServiceWorker.js` was copied verbatim into `dist/` — a script
  able to intercept every fetch on the origin. A `drop-mock-worker` Vite plugin
  now removes it from production output; it stays in `public/` so demo builds
  work. Verified: `GET /mockServiceWorker.js` → 404.

**Housekeeping**

- ~~~1.2 GB of unreferenced models~~ **Done — moved, not deleted.** Each of the
  two trees keeps its own bin, deliberately unmerged, because "unused" is a
  different question in each and a weight retired from one may be live in the
  other:

  | | active | retired to `bin/` |
  |---|---|---|
  | root `models/` | 2.0 GB | 7 files, **1.17 GB** |
  | `smartclass_enrollment_augmentation/models/` | 1.6 GB | 2 files (already binned) |

  Root retirements: `inswapper_128.onnx` (554 MB, deepfake generator),
  `model.safetensors` (460 MB), `1k3d68.onnx` (143 MB), `2d106det.onnx`,
  `model.pth`, `det_2.5g.onnx`, `genderage.onnx`. Every enrollment weight is
  still referenced, so nothing new was moved there.

  Selection was by repo-wide search excluding `.git`, `node_modules`, `dist`,
  `__pycache__` and the model folders themselves — configs and YAML in scope,
  since **a path in a config is a reference**. Two files survive a naive
  "nothing imports it" search and were kept: `glintr100.onnx`, wired by path in
  `config/edge_config.yaml` (`docs/implemented.md` I-18 calls it "entirely
  unreferenced" — that note is stale and wrong), and `FSRCNN_x3.pb`, read by
  `scripts/test_group_attendance.py`.

  `model.safetensors` is the one worth explaining: it is an orphan from an
  incomplete CVLFace download. `cvlface_validator._is_model_dir()` accepts a
  directory only if it holds **both** `config.json` and `model.safetensors`;
  root `models/` has no `config.json`, so the file could never have been loaded.

  Verified after the move — `./models` is bind-mounted `:ro` into three
  services, so the containers saw it live: all 7 containers healthy, and
  `_get_models()` inside `sc_api` still returns `SCRFDDetector` +
  `InsightFaceRecognizer`.

  Reasons live in `models/bin/README.md`. Nothing was deleted; `models/` is
  gitignored, so a delete would have been unrecoverable.
- ~~`frontend/public/mockServiceWorker.js` is untracked~~ **Fixed** — now tracked,
  so demo mode works from a fresh clone without `npx msw init`.
- `smartclass_enrollment_augmentation/data/` (~25 MB) is copied into every EAP
  image by `COPY . /app/`; left in place because the pipeline may read from it at
  runtime, and dropping it would fail at run time rather than build time.

**Frontend backlog**

- 802 raw colour literals remain (down from 856). The ESLint rule should be
  flipped to `error` once that reaches zero. Page migration is complete — zero
  hero banners remain.
- **The student portal had two disagreeing name sets, and all eleven entries
  differed.** `SECTION_LABELS` fed the header while `StudentPortal`'s
  `navCategories` hardcoded its own wording for the sidebar, so the sidebar read
  "Attendance Ledger" while the header directly above it read "Attendance & Daily
  Logs" — same section, same screen, at the same time. **Fixed:** the sidebar's
  wording won (it is what students navigate by, and it is written for a narrow
  column) and moved into `SECTION_LABELS`; `navCategories` now reads from there
  and decides grouping, order and icon only.
- **Three of the four verifier scripts were not in `package.json`.**
  `verify-handlers`, `verify-navigation` and `verify-styles` existed and passed,
  but nothing could invoke them by name, so they never ran in CI. All three are
  wired up now, plus an aggregate `npm run verify`.
- `ScanSequence` is built but not yet wired into `SectionAttendanceScanner`.
- Demo mode (`VITE_DEMO_MODE=1`) breaks login — MSW intercepts `/auth/token` but
  the app does not complete the flow.
- Viewer Overview: three tiles render "—" although the endpoint returns data for
  that role. Not yet isolated.

**Deployment**

- `docker-compose.integrated.yml` (18.3 KB) and the 15 monitoring/EAP Dockerfiles
  received a security and correctness pass but no functional testing.
