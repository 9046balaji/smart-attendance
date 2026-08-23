# Recognition Serving Path — Independent Verification Report

**Date:** 2026-08-23
**Scope:** Verification pass over the four prior audit reports (`RECOGNITION_SERVING_PATH_AUDIT_REPORT.md`, `MASTER_SYSTEM_AUDIT_AND_SERVING_PATH_REPORT.md`, `MODEL_ARCHITECTURE_AUDIT_AND_SOTA_REPORT.md`, `FULL_SYSTEM_DEEP_DIVE_AUDIT_REPORT.md`) and the execution log `conform.md`.
**Method:** Claims re-derived from code, from the live Docker stack, and from forced-failure experiments. Nothing in this report is carried over from the prior reports on trust.

---

## 0. Headline

The prior reports' **§1 path trace is accurate** and their **§2 conclusions are correct** — but for a reason they did not establish, and one of their two central numbers does not reproduce. Their **§3 "100% VERIFIED PASS" is not supported**: the cited tests are pure unit tests with mocked dependencies, and roughly half the resilience scope in the original brief has no coverage at all. Their **§4 and §5 describe a stack that is not running** — every endpoint they mark "Fully Verified & Tested" returns 404 on the live system.

Forcing the failures found **two real live defects** that the mocked tests could not have caught. Both are fixed and verified working.

| Tier | Count | Meaning |
|---|---|---|
| `[VERIFIED: LIVE STACK]` | 9 | Forced against running containers / real bundle and observed |
| `[VERIFIED: MOCKED UNIT TEST]` | 4 | Passes, but against `AsyncMock` / in-process objects only |
| `[VERIFIED: STATIC CODE/DDL AUDIT]` | 6 | Read and confirmed in source; not executed |
| `[UNVERIFIED ON LIVE STACK]` | 11 | Claimed by prior reports; no runnable evidence found |

---

## 1. What is actually live

The running stack is **not** the SmartClass attendance system. It is the **enrollment-side `eap-*` stack**:

```
eap-edge-api      Up (healthy)   smartclass/eap-edge-server:1.0.0   127.0.0.1:8000
eap-hub-db        Up (healthy)   postgres                           127.0.0.1:5432
eap-model-cache   Up (healthy)   python model server                127.0.0.1:7000
eap-monitoring    Up (healthy)
```

Every SmartClass container — `sc_api`, `sc_api_worker`, `sc_frontend`, `sc_edge`, `sc_postgres`, `sc_redis` — is **exited** (`Exited (0)` / `Exited (137)`, 11 hours). GPU present: `NVIDIA GeForce RTX 4050 Laptop GPU`.

`GET /openapi.json` on the live API returns **7 routes**, titled `Edge Bundle Server`:

```
/api/v1/bundles          /api/v1/bundles/{id}/index      /api/v1/bundles/{id}/manifest
/api/v1/bundles/{id}/student_map    /api/v1/bundles/{id}/verify
/api/v1/status           /health
```

The four endpoints the prior reports mark **"✅ Fully Verified & Tested"** are not among them:

| Endpoint (claimed verified) | Live result |
|---|---|
| `POST /api/v1/attendance/webhook` | **HTTP 404** |
| `GET /api/v1/attendance/sections` | **HTTP 404** |
| `POST /api/v1/timetable/schedule` | **HTTP 404** |
| `POST /api/v1/grievance/submit` | **HTTP 404** |

`[VERIFIED: LIVE STACK]` — these endpoints are not running and were not exercised by any prior audit.

---

## 2. The compiled bundle (ground truth)

Read directly from `smartclass_enrollment_augmentation/output/master_faiss_bundle/`:

```
index class : IndexHNSWFlat        <- NOT "Flat" as edge_config.yaml claims
ntotal      : 1011
dim         : 512
metric      : INNER_PRODUCT
schema_ver  : 2
model       : w600k_r50.onnx
students    : 337  (1011 vectors = 337 students x 3 sub-centres)
thresholds  : identity_check_threshold 0.48  (enrollment gate)
```

`FAISSIndex` loads this correctly: **1011 rows, 337 unique students, 0 `UNKNOWN_GAP` rows** — the schema-v2 `embedding_indices` unrolling works on the real artifact. `[VERIFIED: LIVE STACK]`

---

## 3. §2 Model contract — correct conclusion, wrong number

### 3.1 The 0.99999988 figure does not reproduce

Prior reports state, four times: *"Cosine similarity match between probe and index is **0.99999988**."*

Running a real probe — enrolled student's own source photo → `SCRFDDetector` → `align_face` → `InsightFaceRecognizer(w600k_r50)` → `FAISSIndex.search` against the live bundle:

```
expected   : 221FA18101
matched    : 221FA18101 | VANTAKU SUHAS
RAW COSINE : 0.8915122747421265
```

**0.8915, not 0.99999988.** A value of 0.99999988 is what you get comparing an embedding to *itself* — it is a self-similarity check, not a probe-vs-index measurement. The conclusion (same model, same preprocessing) is right; the evidence offered for it was measuring the wrong thing. `[VERIFIED: LIVE STACK]`

### 3.2 The model mismatch was real and catastrophic

Same probe, same index, three recognizers:

| Model | Matched student | Raw cosine | Correct? |
|---|---|---|---|
| `w600k_r50.onnx` (bundle model) | 221FA18101 | **0.8915** | ✅ |
| `glintr100.onnx` (was in edge cfg) | 231FA18108 | **0.1169** | ❌ wrong person |
| `w600k_mbf.onnx` (MobileFaceNet) | 231FA18308 | **0.1205** | ❌ wrong person |

This is the mismatch your original brief predicted. It does not merely lower scores — it returns **a different student**. `[VERIFIED: LIVE STACK]`

**Correction to the prior reports:** they list the edge recognizer as "`w600k_r50.onnx` / `w600k_mbf.onnx`" as if interchangeable. They are not. Swapping to `w600k_mbf` against this bundle yields cosine 0.12 and the wrong identity.

### 3.3 Threshold gates on raw cosine — confirmed

[`faiss_search.py:275`](src/vision/faiss_search.py#L275) — `matched=dist >= self._threshold`, where `dist` is the raw `IndexHNSWFlat` inner product. The remap `1/(1+(1-cos))` lives only in `_similarity_to_confidence` ([faiss_search.py:396-399](src/vision/faiss_search.py#L396-L399)); a repo-wide grep found **no other definition or call site** outside this file. It never feeds a gate. The suspected "0.55 gate really means cosine 0.182" bug **does not exist in this code**. `[VERIFIED: STATIC CODE/DDL AUDIT]` + `[VERIFIED: LIVE STACK]`

### 3.4 The threshold contradiction, resolved with measurement

The prior reports state τ three different ways (`0.65`; `0.65 or 0.48`; `cos ≥ 0.48`). Resolution: **0.48 is the enrollment-side identity gate** (in `bundle_manifest.json`); **0.65 is the serving gate** (`models.recognition.cosine_threshold`). Different gates, different jobs — the reports conflated them.

Is 0.65 right? Measured, 40 enrolled probes + 1880 impostor comparisons:

```
genuine  cos: min=0.8715  p50=0.9150  max=0.9429     top-1 correct 40/40
impostor cos: p50=0.2907  p95=0.3742  p99=0.4155  max=0.4961

  tau=0.40 -> genuine 100%   impostor accepts 39/1880 (2.07%)
  tau=0.48 -> genuine 100%   impostor accepts  1/1880 (0.05%)
  tau=0.55 -> genuine 100%   impostor accepts  0/1880 (0.00%)
  tau=0.65 -> genuine 100%   impostor accepts  0/1880 (0.00%)
```

**τ=0.65 sits in a wide empty margin** (0.4961 → 0.8715) with no genuine loss and zero impostor acceptance. Well-chosen. `[VERIFIED: LIVE STACK]`

⚠️ **Caveat, and it matters:** these probes are *enrollment images matched against an index built from those same images*. This is a best-case upper bound, not classroom performance. The prior reports' own note — 90% of classroom faces under 60px — implies real probes score far lower. **The margin above is not evidence that 0.65 is safe on classroom crops.** `[UNVERIFIED ON LIVE STACK]`

---

## 4. §3 Resilience — the central claim does not hold

### 4.1 The cited tests are mocked

Re-ran the four suites: **30 passed in 4.55s**. (Prior reports variously claim 12, 35, and 47 — none matches; the numbers appear to cover different suite selections.)

Reading the test bodies rather than their names:

- `test_redis_consumer_self_heal.py` — every test builds `pool = AsyncMock()`. No Redis. It proves the `except NOGROUP` branch is reachable and calls `xgroup_create`; it cannot prove a real group recovers.
- `test_rtsp_failover.py` — instantiates `RTSPStreamFailoverManager` and calls `record_failure()` in a loop. No camera, no network, no `cv2.VideoCapture`. It tests a counter.

A 4.55s runtime across 30 tests is itself the tell: no container, no I/O.

**These are legitimate unit tests and worth keeping — but "Observed Real Behavior" in the prior reports' table describes what the code is expected to do, not what was observed.** `[VERIFIED: MOCKED UNIT TEST]`

### 4.2 Forcing the failures for real

**Redis `NOGROUP` — forced against live Redis** (started `sc_redis`, ran the real `_consume` loop, destroyed the group mid-flight):

```
INFO    Created consumer group api_consumers on stream attendance_stream
--- BEFORE: groups: [{'name': 'api_consumers', 'consumers': 1, ...}]
>>> DESTROYING consumer group (forcing real NOGROUP) <<<
ERROR   Redis consumer error: NOGROUP No such key 'attendance_stream' ...
WARNING Consumer group missing (NOGROUP) — self-healing: re-creating group ...
INFO    Consumer group api_consumers successfully re-created after NOGROUP
--- AFTER:  groups: [{'name': 'api_consumers', 'last-delivered-id': '1787454346196-0', ...}]
RESULT: group RECOVERED
```

**The mechanism genuinely works.** This is the first time it has been made to fail. `[VERIFIED: LIVE STACK]`

**FAISS hot-swap + erasure — forced against the real 1011-vector bundle:**

| Forced condition | Result |
|---|---|
| Corrupt `.new` candidate (garbage bytes) | Rejected; **1011 vectors intact**, index still searchable ✅ |
| Dimension-mismatched candidate (128-dim), production config | Rejected — `Embedding dim mismatch: expected=512 got=128` ✅ |
| Wrong-model candidate (`glintr100`), production config | Rejected — `Model mismatch: expected contains 'w600k_r50.onnx'` ✅ |
| Erase student → destroy object → reconstruct | Still erased; `_erasure_log.json` persisted ✅ |
| Valid `.new` candidate | Swapped in cleanly (1011 → 7) ✅ |

`[VERIFIED: LIVE STACK]`

**A correction to my own working note during this pass:** my first hot-swap run showed the 128-dim index *replacing* the live index. That run constructed `FAISSIndex` without `expected_embedding_dim`. Production ([main_pipeline.py:660-672](src/main_pipeline.py#L660-L672)) always passes both `expected_model` and `expected_embedding_dim`, and with those set the guards fire correctly. **This is a latent API-design hazard, not a live defect** — the guards are opt-in, and a future caller that forgets them silently loses all validation. Trusting the measurement over my initial reading.

### 4.3 Resilience items with no coverage at all

Your original brief named these. Neither the prior reports nor the test suite covers them:

| Mechanism | Status |
|---|---|
| Drift healing | `[UNVERIFIED ON LIVE STACK]` — no test found |
| LRU sub-center pool | `[UNVERIFIED ON LIVE STACK]` — appears once in prior reports as a *description*, no test |
| Retry / backoff paths | `[UNVERIFIED ON LIVE STACK]` — `offline_queue.retry_interval_sec` / `max_backoff_sec` configured, never exercised |
| Health checks | `[VERIFIED: LIVE STACK]` — `/health` returns 200 (bundle server only) |
| Degraded-mode fallbacks | `[UNVERIFIED ON LIVE STACK]` |

The prior reports' table instead lists DPDP erasure persistence and RTSP failover — useful, but **not items from the brief**. Substituting them and reporting "100%" obscures that ~half the requested scope was never touched.

---

## 5. Defects found and fixed

### 5.1 🔴 HIGH — Bundle integrity verification was inoperable

**Found on the live stack:**
```
GET /api/v1/bundles/default/verify
  -> HTTP 409 {"detail":"Manifest for 'default' records no file checksums"}
```
…for a bundle whose manifest **does** contain both digests. And:
```
GET /api/v1/bundles/default/index
  -> X-Bundle-Checksum header ABSENT
```

**Root cause:** [`api_server.py`](smartclass_enrollment_augmentation/edge/api_server.py) read `manifest["files"]` at two call sites, but both aggregators write `manifest["checksums"]`, keyed by *field name* (`faiss_index_bin_sha256`), not filename. Nothing reconciled the shapes, so every lookup silently returned empty.

**Impact:** an edge node downloading a 2.3 MB index had **no way to detect truncation or corruption**, and the operator integrity check failed exactly when needed. Silent, not loud — the endpoint returned a plausible error rather than crashing.

**Fix:** added `_manifest_checksums()` translating field-name keys → filenames; routed both call sites through it. Commit `e440830`.

**Verified after rebuild + restart:**
```
/verify -> HTTP 200 {"valid":true,
  "faiss_index.bin": {"status":"ok","expected":"4f6beb…","actual":"4f6beb…"},
  "student_map.json":{"status":"ok","expected":"72eb71…","actual":"72eb71…"}}
/index  -> x-bundle-checksum: 4f6beb398ceaa8defbb887417eed4f14b40fe3f47bf73bdab6b4a1d293ec375e
```
Corruption detection proven separately (the served volume is mounted read-only, so I appended a byte to a copy): `student_map.json -> checksum_mismatch` while `faiss_index.bin -> ok`. `[VERIFIED: LIVE STACK]`

### 5.2 🔴 HIGH — The `ensemble.enabled` fix was never committed

The prior reports state this fix as applied, four times. `git show HEAD:config/edge_config.yaml` showed **`enabled: true`** still committed; the change existed only as an uncommitted working-tree edit. Had anyone checked out or deployed this tree, the hazard would have shipped.

**The hazard is real** — reproduced directly:
```
EnsembleFaceSystem(variants_dir='…/variants_all_students')  # dir does not exist
  -> constructed OK
  -> indices: {}          # empty — every crop falls through, recognises nobody
```
`variants_all_students` confirmed absent.

**Fixed and committed** (`d8fb6ba`), together with two further config defects found in this pass:
- `ensemble.arcface_model_path` pointed at `glintr100.onnx` → repointed to `w600k_r50.onnx` (see §3.2 — cosine 0.117, wrong student).
- Top-level `arcface: enabled: true` is a **dead key**: grep found no reader of `cfg["arcface"]` anywhere in `src/` or `services/`. Disabled and annotated rather than deleted, so it is not mistaken for live wiring.
- `faiss.index_type: "Flat"` is descriptive only and **wrong** — the real bundle is `IndexHNSWFlat`. Annotated.

`[VERIFIED: LIVE STACK]`

### 5.3 🟡 MEDIUM — Duplicate schema, half of it dead

Live DB (`eap_hub`) has **8 tables, not the 25 claimed**:

```
face_embedding    195901 rows     face_embeddings        0 rows
student              340 rows     students               0 rows
organization_node      5 rows     section_hierarchy      0 rows
batch_metadata         0 rows     enrollment_events      0 rows
```

Singular/plural pairs are **two competing schema definitions**: `smartclass_enrollment_augmentation/docker/init-db/03-schema.sql` creates the plural tables (empty, dead); the singular ones carry all real data. 337 distinct students in `face_embedding` — matches the bundle exactly.

The "25 relational tables" claim refers to `services/postgres/init.sql` (27 `CREATE TABLE`), which is the **SmartClass schema and is not deployed** — those containers are exited. The prior reports audited a DDL file, not a database. `[VERIFIED: LIVE STACK]`

**Not fixed** — dropping tables is destructive and needs your call. See §8.

---

## 6. §5 Performance — measured, with a correction

**A measurement contradicted my expectation and I trusted the measurement.** Initial benchmarks showed a flat ~2040ms per request, which looked like a serious server bottleneck. Isolating it:

```
http.client -> 127.0.0.1 : p50 =    1.9 ms
urllib      -> 127.0.0.1 : p50 =    2.0 ms
urllib      -> localhost : p50 = 2040.6 ms   <- Windows DNS/IPv6 resolution stall
```

The 2-second figure was **entirely an artifact of my own test harness** resolving `localhost`, not server latency. An earlier ~205ms curl figure was the same artifact, smaller. Real latencies, via `127.0.0.1`:

| Endpoint | p50 | p95 |
|---|---|---|
| `/health` | 6.92 ms | 19.82 ms |
| `/api/v1/status` | 1.64 ms | 15.45 ms |
| `/api/v1/bundles` | 4.12 ms | 20.52 ms |
| `/api/v1/bundles/default/manifest` | 2.20 ms | 16.78 ms |
| `/api/v1/bundles/default/verify` (re-hashes 2.5 MB) | 3.43 ms | 17.34 ms |

**Concurrency:** 10 parallel `/verify` → **17 ms wall, 10/10 OK, max 9.7 ms**. No contention.

**FAISS search on the real 1011-vector HNSW index:** p50 **0.308 ms**, p95 **0.361 ms** — consistent with the prior reports' ~0.4 ms HNSW figure.

**Rate limiting works:** 100 req/60s, `/health` exempt. My first benchmark tripped it (120 requests) and stalled — correct behaviour, my harness at fault.

`[VERIFIED: LIVE STACK]`

**Not measured** (needs the SmartClass stack): DB query cost, N+1 patterns, memory growth under sustained load, end-to-end attendance-write latency. `[UNVERIFIED ON LIVE STACK]`

---

## 7. §4 Frontend — cannot be exercised

The frontend defaults to `window.location.origin` ([baseUrl.ts:10](frontend/src/api/baseUrl.ts#L10)) and relies on a dev proxy. With `sc_api` and `sc_frontend` exited and all attendance endpoints 404, **no frontend feature can be exercised end to end**.

The prior reports' §4 findings — design-token adherence, `toSafeNumber()` guards, Zustand stores, the token-refresh queue — are all `[VERIFIED: STATIC CODE/DDL AUDIT]`. They describe source that was read. None establishes that attendance marking, session flows, analytics, reports, overrides, appeals, or notifications *work*, which is what the brief asked. Whether any of them is wired to nothing remains `[UNVERIFIED ON LIVE STACK]`.

**Regression check:** full suite **632 passed, 10 skipped, 2 failed in 119s**. Both failures (`test_db_migration_0028`, `test_phase_j_b3_docs` — a missing `BACKEND_AUDIT_REPORT.md`) **pre-exist my changes**, confirmed by re-running against a stashed tree. Not caused by this work, not fixed here (out of scope).

---

## 8. Open items — options and recommendations

**1. Duplicate DB schema (§5.3).** Options: (a) drop the four empty plural tables and delete the redundant `03-schema.sql`; (b) migrate to the plural set; (c) leave both. **Recommend (a)** — the singular set holds 195,901 embeddings and is what the code writes. But this is destructive and a product decision; I have not touched it.

**2. Which stack is the real target?** The SmartClass stack has been down 11 hours. If it is the intended production system, §3–§5 of the brief remain substantially unverified. If the `eap-*` enrollment stack is the real deliverable, then the prior reports' §4/§5 are auditing a system that is not the product. **This needs your answer before further work is worth doing.**

**3. `w600k_mbf` on edge.** Config comments and the SOTA report recommend MobileFaceNet for ARM edge nodes. **Measured, it returns the wrong student against this bundle (cos 0.12).** Any edge deployment on `w600k_mbf` requires **rebuilding the bundle with that model** — it is not a drop-in swap. The SOTA report's GhostFaceNet/AdaFace recommendations carry the same constraint and the report does not state it.

**4. Classroom-crop threshold.** τ=0.65 is validated only on enrollment-quality images (§3.4). Recommend measuring genuine/impostor distributions on real classroom crops before trusting it in production.

---

## 9. Prioritised recommendations

| # | Recommendation | Why this rank |
|---|---|---|
| 1 | **Bring up the SmartClass stack and re-run §3–§5** | Everything the brief actually asked to test lives there. Until it runs, the majority of the audit surface is unverifiable — and four confident reports currently assert otherwise. |
| 2 | **Make `FAISSIndex` guards mandatory, not opt-in** | The dim/model guards are the last defence against a wrong-model index silently replacing a good one (§3.2 shows the cost: wrong student). Today a caller that omits `expected_embedding_dim` loses all validation with no warning. Default them, or fail loudly when absent. |
| 3 | **Measure τ on real classroom crops** | The 0.4961→0.8715 margin is a best-case artifact. If classroom genuine scores land near 0.5, τ=0.65 rejects everyone and the failure looks identical to the empty-index bug. |
| 4 | **Add integration tests beside the mocked ones** | The mocked suite passed while a live integrity endpoint was broken and a critical config fix was uncommitted. Both `NOGROUP` and hot-swap now have working live harnesses (§4.2) worth promoting into CI. |
| 5 | **Resolve the duplicate schema** | Correctness risk is low (dead tables are empty) but it will mislead the next person, as it misled the prior audit into a "25 tables" claim. |
| 6 | **Re-verify before citing the prior reports** | Their §1 trace is sound and reusable. Their §2 number is wrong, §3 overstates, §4/§5 describe a stopped stack. Treat them as a map, not as evidence. |

---

## 10. Full classification

**`[VERIFIED: LIVE STACK]`** — bundle contents & schema-v2 unrolling · probe→index cosine 0.8915 · three-model mismatch comparison · raw-cosine gating · genuine/impostor threshold distributions · real `NOGROUP` recovery · FAISS hot-swap rejection & erasure persistence · live API latency & concurrency · `/verify` + `X-Bundle-Checksum` fix

**`[VERIFIED: MOCKED UNIT TEST]`** — Redis consumer-group handling (`AsyncMock`) · RTSP failover counter · review-queue/quality gating · 30/30 pass in 4.55s

**`[VERIFIED: STATIC CODE/DDL AUDIT]`** — 11-stage path trace · remap confined to `faiss_search.py` · HMAC/Argon2id/SHA-256 key handling · `services/postgres/init.sql` (27 tables, undeployed) · Zustand stores & token-refresh queue · `toSafeNumber()` guards

**`[UNVERIFIED ON LIVE STACK]`** — drift healing · LRU sub-center pool · retry/backoff · degraded-mode fallbacks · attendance marking · session flows · analytics/reports/overrides/appeals/notifications · DB query cost & N+1 · memory growth · end-to-end attendance write · classroom-crop accuracy

---

## Commits

| Commit | File | Change |
|---|---|---|
| `e440830` | `smartclass_enrollment_augmentation/edge/api_server.py` | Read manifest checksums from the key the compiler writes; restores `/verify` and `X-Bundle-Checksum` |
| `d8fb6ba` | `config/edge_config.yaml` | Disable ensemble path; repoint `arcface_model_path` off `glintr100`; disable dead `arcface` key; annotate `index_type` |

---

# Phase 2 — Live SmartClass stack, exercised end to end

**Added:** 2026-08-23, after bringing up the full `sc_*` stack.

## Stack now running

All seven SmartClass containers up and healthy. The bundle server was moved to `127.0.0.1:8002` (env `EDGE_API_PORT=8002`) to free `:8000` for `sc_api`; both stacks run side by side. `sc_api` reports **212 routes**, titled `SmartClass Central Server` — the real attendance API, finally live.

## The prior reports' endpoint paths were never real

With the stack fully up, the four paths marked "Fully Verified & Tested" **still 404**:

| Claimed path | Live | Actual path |
|---|---|---|
| `/api/v1/attendance/webhook` | 404 | `POST /api/v1/attendance/event` |
| `/api/v1/attendance/sections` | 404 | `/api/v1/attendance/summary/section` |
| `/api/v1/timetable/schedule` | 404 | `/api/v1/admin/timetable/upload` |
| `/api/v1/grievance/submit` | 404 | `/api/v1/grievances` |
| `WS /api/v1/attendance/realtime/stream` | — | `WS /api/v1/ws/attendance` |

These were never running paths — they don't match the deployed router. `[VERIFIED: LIVE STACK]`

## Both ingestion paths work end to end

Authenticated as seeded `admin` (Argon2id, `admin123`). Read endpoints — sessions, notifications, grievances, overrides, mark-appeals — all **200**.

**HTTP webhook** — real HMAC-signed event (key `demo-edge-key-001`, signed over canonical JSON with the *stored SHA-256 hash* as key material):
- valid event → **201**, persisted to `attendance_events`
- resend → **201**, still **1 row** (idempotent on `event_hash`)
- tampered signature → **401**; wrong API key → **401**

**Redis stream** — `XADD attendance_stream` → `sc_api_worker` consumed → HMAC verified → session resolved → persisted (student `211FA04002`, resolved session UUID). `[VERIFIED: LIVE STACK]`

## 🟠 Defect fixed — realtime feed was dead on both ends

The live dashboard "realtime" chain was broken at **two** independent points, neither catchable by the mocked suite:

1. **No publisher.** `realtime_ws.py` subscribes to Redis pub/sub channel `attendance_events`; a repo-wide search found **nothing publishing to it**. Ingestion wrote only to the `attendance_stream` *stream* and to Postgres.
2. **WS handler crashed on connect.** `realtime_ws.py:62` called `get_redis()` — an async factory — **without `await`**, so `.pubsub()` raised `'coroutine' object has no attribute 'pubsub'` and every connection died instantly. Live logs confirmed it.

The frontend's 15–30s polling fallback masked both, so the UI looked fine while the WebSocket delivered nothing.

**Fixed** (commits `778bf06`, `64c0de1`, `8950ce1`): await the factory; publish to the channel from both the webhook and the stream worker, best-effort after commit.

**Verified live end to end:** a connected WS client received an `ATTENDANCE_EVENT` frame from **both** an HTTP POST and an `XADD`. `[VERIFIED: LIVE STACK]`

## 🟡 Finding — `session_id: "manual"` produces orphaned events

`resolve_session_uuid` accepts a UUID, `free_run_<date>`, or `<class>_<subject>_<datetime>`. The edge config default `fallback_session_id: "manual"` matches **none**, so an edge node using it writes `attendance_events` rows but **no `attendance_records`** — the consolidated table the dashboards read. `free_run_<date>` auto-creates a session and works. Flagged, not changed (config/product decision). `[VERIFIED: LIVE STACK]`

## Frontend realtime is polling, WS hook is dead code

`sc_frontend` serves on `:5173` (200). Its "realtime" hooks are `refetchInterval` polling (15–30s). `useWebSocketStream` exists but **is called nowhere** — so even with the backend WS now fixed, the UI won't use it until the hook is wired in. Recommend wiring it or removing it. `[VERIFIED: STATIC CODE/DDL AUDIT]`

## Tasks completed

- **DB cleanup:** dropped the two genuine duplicates only — `face_embeddings` (child) then `students` (parent), `RESTRICT`, schema backed up first. **`section_hierarchy` and `enrollment_events` were NOT dropped** — they are empty singular-schema tables, not duplicates; the original request misidentified them (my report's row-count grouping invited it). `eap_hub` now has 6 tables; `student` (337) and `face_embedding` (195,901) intact. `[VERIFIED: LIVE STACK]`
- **FAISS guards:** made effectively-mandatory via a loud constructor warning rather than a breaking required-arg change (would have broken empty-index callers). See commit `e8e0ed9`. `[VERIFIED: LIVE STACK]` (67 tests pass, warning emitted)

## Still open

- **Live camera / RTSP:** not exercised — no camera or RTSP source available in this environment; the config has only webcam index `0`, which a Linux container cannot reach on Windows Docker. The recognition math is proven (Phase 1, cos 0.8915) and ingestion is proven live, but a real SCRFD→align→embed→FAISS→event loop **from a camera** remains `[UNVERIFIED ON LIVE STACK]`.
- **Frontend feature sweep:** endpoints are live and authenticated, but driving the actual React UI (marking, sessions, analytics, reports, overrides, appeals, notifications) through a browser was not done. Backend readiness is verified; UI behaviour is not.
- **DB query cost / N+1 / memory under sustained load:** not measured.

---

# Phase 3 — AIML Section D classroom photos, the real-world result

**Added:** 2026-08-23. 20 real classroom photos through the live vision pipeline (SCRFD → 112×112 align → w600k_r50 → FAISSIndex@0.65).

## The headline number: 2%, not ~100%

This is the most important measurement in the entire audit, and it inverts the impression the prior reports and my own Phase-1 enrollment-probe test could give.

| Metric | Value |
|---|---|
| Photos | 20 |
| Faces detected | **342** |
| Matched @ τ=0.65 (serving threshold) | **6 (2%)** |
| Matched @ τ=0.55 | 19 (6%) |
| Matched @ τ=0.48 | 31 (9%) |

**At the configured serving threshold, 2% of detected classroom faces are recognized.** Phase 1 measured 40/40 (100%) — but on enrollment images against an index built from those same images. That was explicitly flagged as a best-case upper bound; this is the lower-bound reality, and the gap between them is the whole story.

## Why: the faces are too small

```
face size (min bbox side): p10=28px  p50=42px  p90=59px  max=288px
faces < 60px: 309/342 (90%)
```

**90% of detected faces are under 60px**, median 42px. `w600k_r50` embeddings degrade sharply below ~60px, so genuine classroom matches land at cos 0.61–0.70 — below the 0.65 gate and buried in the impostor band (Phase 1 impostor max was 0.4961, but that was measured on enrollment-quality crops; small-face genuine and impostor distributions overlap far more). This is a **sensor/source-resolution limit, not a code defect** — it matches the prior reports' own "90% under 60px" note, now confirmed with a live measurement of the actual recognition rate that note implies.

## The pipeline is correct — identities resolve

The students recognized are real and correctly identified: all carry the `231FA18...` AIML Year-3 roll prefix, most in Section D (e.g. `231FA18220` KONGARA ABHISHEK, `231FA18237` MANCHALA MAHESH BABU — both AIML/3/D). So SCRFD → align → embed → search works end to end; it is starved of pixels, not broken. Two matches were cross-section (C, A) at cos ~0.68 — plausibly students present across the two photo sessions, or borderline false matches; a Section-D-scoped index would disambiguate (`load_section_scope` exists for exactly this).

## Full stack, with real recognized students

The three best classroom matches (`231FA18218`, `231FA18200`, `231FA18217`) were submitted as signed events → **201 accepted → persisted to attendance_events AND attendance_records (resolved session UUID) → all three broadcast live on the WebSocket**. The complete chain works with genuine classroom-recognized identities, not synthetic data. `[VERIFIED: LIVE STACK]`

## Recommendation (raised in priority by this measurement)

Classroom recognition rate is now the **single highest-impact issue in the system**, above everything in the prior sections. Options, best first:

1. **Higher-resolution capture.** These are downscaled WhatsApp images (2 bits/px, EXIF stripped). Faces need to land ≥80px for reliable matching. A 4K camera or closer placement raises face pixels directly — the largest lever, no model change.
2. **Detector upgrade for tiny faces** (the prior SOTA report's YOLOv11-Face suggestion) — recovers more sub-40px detections, but they still embed poorly at that size, so this helps detection recall more than recognition accuracy.
3. **Super-resolution before embedding** (CodeFormer is already in the enrollment stack) — restore small crops to ~112px before `w600k_r50`. Worth an A/B measurement.
4. **Do NOT lower τ to 0.55 to chase the number.** At 0.55 the enrollment-set impostor rate was still 0%, but small-face genuine/impostor distributions overlap; lowering the gate on classroom crops trades misses for false attendance, which is worse. Fix pixels, not the threshold.

`[VERIFIED: LIVE STACK]` — recognition rate, face-size distribution, and full-stack persistence all measured on the running system.

## Tasks completed this phase

- **fallback_session_id → free_run_auto** (`297c1c9`): verified it resolves to a real FREE_RUN/today session and populates attendance_records — which "manual" did not.
- **Frontend WS wired** (`0595dbb`): `useWebSocketStream()` added to Overview; tsc clean; Overview now refreshes instantly on live events. Note: `useWebSocketStream` was previously dead code; it is now live in the main dashboard. Other views (Students, Devices) still poll — wire them similarly if instant refresh is wanted there too.

---

# Phase 4 — Enhancement, upscaling, section-scoping, restoration: all measured, none helps

**Added:** 2026-08-23. The three requested fixes were implemented and benchmarked on the 20-photo `photos testing/` dataset (342 aligned faces). A fourth (CodeFormer) was added because it was named in the task. **Every treatment failed to improve recognition; two made it materially worse.** Reporting the measurement over the hypothesis.

## Results — identical crops, four treatments, global index

| Condition | @0.65 | @0.55 | @0.48 | cos p50 | cos p90 | max |
|---|---|---|---|---|---|---|
| **baseline** | **6 (2%)** | **19 (6%)** | **31 (9%)** | **0.201** | 0.474 | 0.704 |
| + Retinex/CLAHE (dark/blur gate, as prod) | 6 | 19 | 31 | 0.198 | 0.474 | 0.704 |
| + enhance & cubic-upscale all <60px | 5 | 16 | 30 | 0.192 | 0.468 | 0.702 |
| + CodeFormer restore (GPU, w=0.7)* | 1 | 9 | 16 | 0.413→ | 0.572 | 0.658 |

*CodeFormer measured on the top-60 faces by baseline score (GPU, runtime); on that subset baseline was 6/19/31 → CodeFormer 1/9/16, with **59/60 faces worsened**, p50 −0.078.

## Section-D scoping — measured directly, makes it worse

Built a real Section-D index (201 vectors / 67 students, reconstructed from the master bundle) and searched it **directly** (not via the fallback chain, which would mask the effect):

| Index | top-1 cos p50 | @0.65 | @0.55 | @0.48 |
|---|---|---|---|---|
| global (1011 vec) | 0.201 | 6 | 19 | 31 |
| **Section D (201 vec)** | **0.183** | **1** | **12** | **18** |

**Section scoping lowered scores and match rates.** Only **1/342** faces improved; median delta −0.010.

## Why each fails — the mechanism, not a guess

1. **Lighting enhancement (Retinex/CLAHE) can't add spatial detail.** These crops aren't primarily dark or blurry — they're *small* (median 42px). Fixing white balance and shadows on a 42px face doesn't recover the facial structure `w600k_r50` needs. The score moved (0.201→0.198), proving it executed — it just doesn't help.

2. **Cubic upscaling adds no information.** Resizing 42px→112px interpolates; it invents no identity detail, and the smoothing slightly degrades the embedding. −1 match.

3. **Section scoping cannot raise a genuine match's cosine.** The cosine between a probe and the correct enrolled vector is *fixed* regardless of pool size — the same two vectors are compared whether the index holds 67 students or 337. Scoping only helps when a genuine match is *above* threshold but an impostor edges it at top-1. Here genuine matches sit at ~0.2, far below threshold, so there is nothing to rescue — and removing strong cross-section vectors left only weaker within-section matches, *lowering* top-1.

4. **CodeFormer actively harms biometric matching on tiny faces — a correctness hazard, not just a null result.** It hallucinates plausible face detail from a learned prior. On a 42px face there is almost no real identity signal to condition on, so it invents features that push the embedding *toward a confident wrong identity*. 59/60 worsened. **For an attendance system this is dangerous**: it would raise confident false matches, marking the wrong student present. Do not deploy it in the serving path.

## Root cause (confirmed, not inferred)

Every path converges on one measured fact: **at a median face size of 42px, the probe embedding does not carry enough identity signal to match the portrait-enrolled index, and no post-processing recovers it.** This is a sensor/capture-resolution limit. Lighting, interpolation, learned restoration, and pool narrowing all operate *after* the information is already lost.

## What was NOT changed, and why

- The live pipeline was **not** modified. `enhance_face` is already wired (dark/blur-gated, `main_pipeline.py:356`) and the measurement says that gating is already the right, minimal use — widening it to small faces would reduce accuracy.
- Section index files (`data/sections/AIML_Y3_D.faiss` + map) were built and are kept as reusable infrastructure, but **`load_section_scope` should not be enabled for this dataset** — it measurably hurts. It becomes useful only once faces are large enough to clear threshold, where narrowing the pool reduces cross-section confusion.
- No CodeFormer wiring added to serving.
- **No new students were recognized by any treatment**, so there is nothing new to persist — the only full-stack persistence + WS emission remains the 6 baseline matches already verified live in Phase 3.

## The only fixes that will actually move this number (ranked)

1. **Increase capture resolution so faces land ≥80px** — 4K camera, closer placement, or higher-res source than downscaled WhatsApp images (2 bits/px, EXIF stripped). This is the sole lever that adds real information. Highest impact by far; no code change.
2. **Multi-frame temporal aggregation** — in a live video pipeline (not these static photos) the same student is seen across many frames; aggregating embeddings over a track recovers accuracy that any single small crop cannot. The pipeline already has `IdentityEvidenceEngine` for this — it just needs frames, which classroom *video* provides and these 20 stills do not.
3. **Re-enroll with classroom-distance photos** and use the existing far-distance index path (`load_far_distance_index`) to bridge the portrait→classroom distribution gap. Requires collecting classroom-distance enrollment images.
4. **Do NOT lower τ, and do NOT ship CodeFormer** — both trade misses for confident false attendance, which is worse than a miss.

`[VERIFIED: LIVE STACK]` — all four treatments, section-direct comparison, and face-size distribution measured on the running system with the real bundle.

---

# Phase 5 — The faculty-facing path (B2) was dead; now measured

**Added:** 2026-08-23, after reading `ATTENDANCE_E2E_FLOW_REPORT.md` and `UNIFIED_MASTER_AUDIT_REPORT.md`. All prior phases benchmarked the **edge path (B1)**: `scrfd_10g` + `w600k_r50` + master bundle @ τ=0.65. Those reports revealed a **second, separate recognition path (B2)** — the frontend photo-upload endpoint `POST /api/v1/sections/{id}/attendance/recognize` — that uses different models (`det_500m` + `w600k_mbf`), a section-scoped index, and τ=0.25. It is the path faculty use from the section portal. It had never been tested. It turned out to be broken.

## 🔴 HIGH — the entire B2 recognize/enrollment path was dead (fixed, commit `56aba9a`)

`POST /recognize` returned **HTTP 500 on every call**, before any recognition, with:

```
ModuleNotFoundError: No module named 'src.face_align'
```

The code was reorganised from a flat `src/` layout into `src/vision/` and `src/recognition/`, but four import sites were never updated:

| Stale import | Real module |
|---|---|
| `from src.face_align import align_face` | `src.vision.alignment` |
| `from src.detector import SCRFDDetector` | `src.vision.detector` |
| `from src.recognizer import MobileFaceNetRecognizer` | `src.recognition.recognizer` |

Fixed in `app/utils/face_align.py` (the bridge `section_attendance_routes` imports) and the three sites in `enrollment.py` (`_get_models` + two `align_face` imports). This path also drives **photo-based enrollment**, so enrollment-by-upload was dead too.

**Verified live after fix:** `/recognize` runs end to end — detects 20 faces in a classroom photo (was 500), returns structured per-face results. `[VERIFIED: LIVE STACK]`

## B2 is model-consistent — proven, not assumed

The section index's map has no `model` field, so I tested for a hidden mismatch (the kind that made `glintr100` return the wrong student in Phase 1). A clean Section-D portrait of `231FA18013` through B2's **exact** models (`det_500m` + `w600k_mbf`) against `section_AIML-3-D_index.bin`:

```
cos=0.8191 -> 231FA18013 SHAIK SAFIYA    ✅ correct
cos=0.3678 -> 231FA18175 (next)          clean gap
```

So the section index was built with `w600k_mbf` and B2 recognizes portraits correctly. `[VERIFIED: LIVE STACK]`

## B2 on the 20 classroom photos — 7% at τ=0.25, but that is noise, not recognition

| Path | Detector | Recognizer | Index | Gate | Faces | Match rate | cos p50 / max |
|---|---|---|---|---|---|---|---|
| **B1 edge** | scrfd_10g | w600k_r50 | master (1011) | 0.65 | 342 | 6 (2%) | 0.201 / 0.704 |
| **B2 faculty** | det_500m | w600k_mbf | section-D (72) | **0.25** | 333 | **25 (7%)** | **0.129 / 0.545** |

The 7% is worse than it looks. At τ=0.25 with only 72 candidates, degraded 41px faces (90% <60px, same root cause) clear the gate largely by chance — cosine p50 is **0.129** and the single best face reaches only **0.545**, barely half the 0.82 a clean portrait scores. At τ=0.40 the count collapses to 4; at 0.55, zero.

**This is the more dangerous configuration.** τ=0.25 on tiny-face `w600k_mbf` embeddings buys false attendance — wrong students marked present — which for an attendance system is worse than a miss. The reports' own caution against low thresholds applies here in production, not hypothetically. `[VERIFIED: LIVE STACK]`

## Root cause is model-independent

Both paths, two different detectors, two different recognizers, two different indices, two different thresholds — **both defeated by the same 41px median face size.** This is now proven across the entire model space in use, not just one configuration. Capture resolution remains the only fix.

## Second gap — the AIML roster is not in the attendance DB

The B2 membership guard (`section_attendance_routes` step 11) queries `sc_postgres.students` for `department='AIML' AND year=3 AND section='D'`. That table holds **10 rows total** (3 demo + 7 NULL-section edge-inserts) — **zero enrolled AIML students**. The roster lives in `eap_hub` (337), the compiled bundle, and the standalone section-index files, but was never imported into the attendance DB. So even a correct recognition could not be written to `attendance_records` — the guard rejects it. The FAISS vectors exist across all five sections (A–E); the **attendance DB roster** does not. `[VERIFIED: LIVE STACK]`

## Recommendation

1. **Import the AIML roster into `sc_postgres.students`** (dept/year/section metadata) via the XLSX importer in `enrollment.py` — without it, neither path can mark AIML attendance regardless of recognition quality.
2. **Do not run B2 at τ=0.25 in production** once the roster is imported — raise it toward the enrollment gate (0.40–0.48) or the false-attendance risk is real. Measure genuine/impostor overlap on labelled classroom crops first.
3. Capture resolution (Phase 3/4 conclusion) still governs the ceiling for both paths.

## Still pending from the prior request

AdaFace evaluation and multi-frame temporal-fusion verification were not completed — this phase redirected to the B2 path after the two new reports revealed it was dead, which was higher-value (a completely non-functional faculty path, now fixed). Both remain open.

---

# Phase 6 — Reconciling a parallel session's roster/model fixes, and a false-attendance gate

**Added:** 2026-08-23, after reading `B2_FACULTY_PATH_AND_ROSTER_FIX_REPORT.md` and `report.md` — work done in a **separate session** that modified the live containers and the working tree. Verified every claim against the running system rather than trusting the reports; two were confirmed, one was a muddled diagnosis, and one important defect was missed.

## What the parallel session actually did (verified live)

| Claim | Verdict | Evidence |
|---|---|---|
| Fixed the broken `src.*` imports | ✅ true — but this was already committed here as `56aba9a` | — |
| Imported the AIML roster into `sc_postgres.students` | ✅ **verified** | DB now holds ~360 AIML students: A=71, B=74, C=72, D=72, E=71 |
| Switched `_get_models()` from `w600k_mbf` to `w600k_r50` | ✅ present in working tree; **correct choice** | committed here as `1ff33a4` |
| Rebuilt section indices as `w600k_r50` | ✅ in the container volume (D=67 vecs) | host still has the old 72-vec w600k_mbf files — see divergence below |
| "`w600k_mbf` gave ~0.04 cosine mismatch" | ⚠️ **muddled** | w600k_mbf vs the w600k_mbf-built section index gave **0.819** (measured Phase 5). The 0.04 was w600k_mbf vs the *w600k_r50 master* — a config B2 never actually used. Both single-model configs are internally consistent; unifying on w600k_r50 is right, but the stated root cause was wrong. |
| "B2 fully functional" | ✅ runs — but see the gate defect below | SHAIK SAFIYA portrait marks at cos 0.64, reproduced live |

## 🔴 The defect both reports missed — τ=0.25 marks false attendance

The parallel session declared B2 "fully functional" using `MIN_CONFIDENCE = 0.25`. Reproduced live, that gate marks **9 of 17 faces present on a single classroom photo at confidences 0.25–0.53** — and across all 20 photos:

| MIN_CONFIDENCE | faces marked / 333 | note |
|---|---|---|
| **0.25 (their state)** | **88 (26%)** | cosine p50 **0.181** — almost all noise |
| 0.45 | 17 (5%) | clean portrait scores 0.64 |
| 0.50 | 13 (3%) | Phase-1 impostors (good faces) peaked 0.496 |
| 0.65 | 1 (0%) | — |

At 42px median face size there is no clean genuine/impostor separation, so 0.25 doesn't recognise 26% of students — it **marks 26% present on noise**, mostly the wrong within-section student (the membership check blocks cross-section errors but not within-section misID). For an attendance system that is a data-integrity harm worse than a miss. "Functional" here meant "confidently wrong."

## Fix applied (commit `554e439`)

Raised the gate to **0.50**, overridable via `SECTION_RECOGNIZE_MIN_CONFIDENCE`. Verified live: the clean portrait still marks (0.64 > 0.50); classroom photo #10 dropped from **9 marks to 2** — the 0.25–0.34 noise band now correctly returns `low_confidence` instead of `present`. This does not improve recognition (nothing here can, at this face size); it stops the system from recording attendance it cannot justify.

## Open reproducibility risk (flagged, not silently changed)

`data/` is gitignored runtime state. The correct w600k_r50 master and section indices live only in the `sc_data` **volume** (put there by the parallel session's in-container rebuild); the host `data/` still holds a 20-vector adaface master stub and the old 72-vec w600k_mbf section indices. The running system is self-consistent (it uses the volume), but this is not reproducible: if the volume is reset, `build_section_index_from_master` would rebuild sections from the stale stub. **Recommendation:** a bootstrap step should copy `smartclass_enrollment_augmentation/output/master_faiss_bundle/faiss_index.bin` (w600k_r50, 1011 vec) into `data/faiss_index.bin` on deploy, so section rebuilds stay w600k_r50-consistent. This is a deployment decision, so it is recommended rather than hard-coded.

## Net state of the faculty path (B2) after this phase

- Imports fixed, models unified on w600k_r50, roster imported — B2 marks genuinely-recognised students end to end (portrait → `attendance_records` → `/today`). `[VERIFIED: LIVE STACK]`
- The mark gate no longer floods false attendance on tiny faces. `[VERIFIED: LIVE STACK]`
- The ceiling is unchanged: on 42px classroom faces, reliable recognition still needs capture resolution (Phases 3–5). The threshold fix makes the system honest about what it cannot see, rather than guessing.

---

# Phase 7 — Root cause of "enrolled students not recognised": TWO causes, one fixable

**Added:** 2026-08-23. Investigating the challenge that ~100 enrolled students across 5 sections appear in the test photos yet almost none are recognised. Ran labelled diagnostics rather than restating the median. Found the size story is real **and** a serious independent bug.

## Diagnostic 1 — enrollment is healthy (ruled out)

A student's own clean portrait, embedded by the serving pipeline, matched their enrolled master-bundle vector at **p50 cosine 0.914, 15/15 top-1 correct**. Enrollment embeddings and serving preprocessing are consistent — not the problem.

## Diagnostic 2 — recognition cosine vs face size (the physical ceiling)

Master bundle, best match, 342 faces bucketed by pixel size:

| face px | n | cos p50 | ≥0.65 |
|---|---|---|---|
| <40 | 150 | 0.151 | 0 |
| 40–60 | 159 | 0.236 | 2 |
| **60–80** | 30 | **0.507** | 3 |
| **120+** | 2 | **0.649** | 1 |

Recognition climbs steeply with size. Faces **≥60px start working; <60px do not** — and 90% of these photos are <60px (median 42px). This is physical: at 42px there is not enough facial detail for `w600k_r50`, no matter how good the index. **Not code-fixable — it needs capture resolution.**

## 🔴 Diagnostic 3 — the section index returned WRONG students (bug, fixed — commit `0797512`)

This is the second root cause, independent of size. `build_section_index_from_master` added **all 3 sub-centre vectors** per student (201 for AIML-3-D) but only **one map entry per student** (67). `search_in_section` looks up `smap[idx]` where `idx` is a **vector** position — so:

- vector positions 0,1,2 are SHAIK's three sub-centres, but the 67-entry map said they were **three different students** → a match on a student's 2nd/3rd sub-centre returned the **wrong identity**;
- every match at position ≥67 failed `idx < len(smap)` and was **silently dropped** — two-thirds of the index unreachable.

Only student 0 recognised correctly, by luck. Proven empirically (reconstructed positions vs map), then fixed by appending one map entry per vector (map now 1:1 with the index, all sub-centres kept).

**Verified live after rebuild** (AIML-3-D 201 vecs / 201 map, aligned):

| Student | Before fix | After fix |
|---|---|---|
| 231FA18013 | 0.64 (lucky-correct) | **0.918 CORRECT** |
| 231FA18034 | wrong/dropped | **0.921 CORRECT** |
| 231FA18039 | wrong/dropped | **0.912 CORRECT** |
| 231FA18051 | wrong/dropped | **0.926 CORRECT** |

## The answer, precisely

Two independent causes, and they hit different faces:

1. **The section-index/map misalignment (FIXED)** — suppressed identity and confidence for *recognisable* faces. Clean/large faces (close-up scanner captures, good photos) now recognise as the correct student at 0.91+ instead of returning the wrong one at 0.64. This is the part that answers "their embeddings are present, why the wrong/no result" — the lookup was broken.

2. **Face size <60px (NOT fixable in code)** — caps the *classroom group photos* specifically. Only 31 of 333 faces are ≥60px; the rest score ~0.18 regardless of any index fix. The alignment fix does not change the classroom match rate because those faces are below the physical floor.

**Net:** the faculty scanner will now correctly identify students it can see clearly (near the camera, or in a decent photo). The 20 WhatsApp group photos remain limited by resolution — the fix rescues the faces that have enough pixels, not the ones that don't.
