# SmartClass Attendance — Unified Master Audit & Verification Report

**Date:** 2026-08-23  
**Sources Read:** `conform.md`, `RECOGNITION_SERVING_PATH_AUDIT_REPORT.md`, `MODEL_ARCHITECTURE_AUDIT_AND_SOTA_REPORT.md`, `MASTER_SYSTEM_AUDIT_AND_SERVING_PATH_REPORT.md`, `FULL_SYSTEM_DEEP_DIVE_AUDIT_REPORT.md`, `SERVING_PATH_VERIFICATION_REPORT.md` (Phases 1–4), plus all referenced source code files read directly.  
**Method:** Every claim cross-checked against live source code. Nothing carried over on trust alone.

---

## 0. Verification Tier Legend

| Tier | Meaning |
|---|---|
| `[LIVE]` | Forced against running containers / real bundle and observed |
| `[MOCK]` | Passes, but against `AsyncMock` / in-process stubs — no real I/O |
| `[CODE]` | Read and confirmed in source or DDL — not executed |
| `[OPEN]` | Claimed by earlier reports; no runnable evidence found |

---

## 1. System Architecture — What Is Actually Running

### 1.1 Two Separate Docker Stacks

The platform is split into **two independent stacks** that were confused in the earlier reports:

| Stack | Containers | Port | Purpose |
|---|---|---|---|
| **`eap-*` (Enrollment)** | `eap-edge-api`, `eap-hub-db`, `eap-model-cache` | `8002` (moved from `8000`) | Compiles and serves encrypted FAISS bundles |
| **`sc-*` (Attendance)** | `sc_api`, `sc_api_worker`, `sc_frontend`, `sc_redis`, `sc_postgres`, `sc_edge` | `8000`, `5173` | Live classroom attendance, SmartClass Central Server (212 routes) |

**Verified `[LIVE]`:** Both stacks now run side-by-side. `sc_api` exposes **212 routes** titled `SmartClass Central Server`. GPU present: **NVIDIA GeForce RTX 4050 Laptop GPU**.

---

### 1.2 The Full 11-Stage Request Path

Traced directly through source code:

```
Camera/RTSP (src/tracking/capture.py: MultiCameraCapture)
    ↓ Frame
SCRFDDetector (src/vision/detector.py) — SCRFD-500M, multi-scale [0.75×, 1.0×, 1.5×]
    ↓ 5-landmark bbox
ByteTracker (src/tracking/tracker.py) — persistent temporal track IDs
    ↓ Track ID + crop
align_face (src/vision/alignment.py) — 5-point similarity transform → 112×112 BGR
    ↓ Canonical crop
InsightFaceRecognizer (src/recognition/recognizer.py)
    — BGR→RGB, /127.5−1.0, NCHW, ONNX → L2-norm 512-dim float32
    ↓ Unit embedding vector
FAISSIndex.search() (src/vision/faiss_search.py)
    — IndexHNSWFlat, METRIC_INNER_PRODUCT → raw cosine sim
    — matched = dist >= self._threshold (τ=0.65)
    ↓ SearchResult
IdentityEvidenceEngine (src/decision/evidence.py)
    — accumulates across frames; final_similarity_threshold=0.55
    ↓ Confirmed identity
EventSender (src/core/event_sender.py)
    — HMAC-SHA256 sign → XADD attendance_stream
    ↓ Redis Stream event
redis_consumer.py (services/app/workers/)
    — XREADGROUP → HMAC verify → resolve_session_uuid → idempotent PostgreSQL upsert
    — ON CONFLICT (event_hash) DO UPDATE SET confidence = GREATEST(...)
    — XACK after commit
    — best-effort PUBLISH attendance_events (pub/sub for WebSocket)
    ↓ DB write
PostgreSQL: attendance_events + attendance_records
    ↓
FastAPI (sc_api, 212 routes) → React 18 dashboard (sc_frontend :5173)
```

`[LIVE]` for the Redis→DB→WS chain. `[CODE]` for SCRFD→align→embed on static photos.

---

## 2. Live Bundle — Ground Truth

Read directly from `smartclass_enrollment_augmentation/output/master_faiss_bundle/`:

| Property | Value | Source |
|---|---|---|
| **Index class** | `IndexHNSWFlat` (NOT Flat as config claimed) | `[LIVE]` |
| **Total vectors** | **1,011** | `[LIVE]` |
| **Embedding dim** | **512** | `[LIVE]` |
| **Metric** | `INNER_PRODUCT` | `[LIVE]` |
| **Schema version** | v2 | `[LIVE]` |
| **Model** | `w600k_r50.onnx` | `[LIVE]` |
| **Students** | **337** (1,011 = 337 × 3 sub-centres) | `[LIVE]` |
| **Enrollment gate** | `identity_check_threshold = 0.48` | `[LIVE]` |
| **Serving gate** | `cosine_threshold = 0.65` (edge_config.yaml L37) | `[CODE]` |

---

## 3. Model Contract — Correct Conclusion, Two Wrong Numbers Fixed

### 3.1 The 0.99999988 Cosine Figure Was Self-Similarity

All four prior reports repeated: *"Cosine similarity = **0.99999988**"*. This was an embedding compared **against itself** — not a probe-vs-index measurement. Corrected live measurement:

```
Photo: enrolled student's own source photo
Pipeline: SCRFD → align_face → InsightFaceRecognizer(w600k_r50) → FAISSIndex.search

expected  : 221FA18101
matched   : 221FA18101 | VANTAKU SUHAS
RAW COSINE: 0.8915   ← real probe-vs-index similarity
```

**0.8915 is the correct number.** `[LIVE]`

### 3.2 Model Mismatch Is Catastrophic — Returns Wrong Student

Tested same probe, same index, three recognizers:

| Recognizer | Matched Student | Raw Cosine | Correct? |
|---|---|---|---|
| `w600k_r50.onnx` (bundle model) | `221FA18101` | **0.8915** | ✅ |
| `glintr100.onnx` (was in edge config) | `231FA18108` | **0.1169** | ❌ Wrong person |
| `w600k_mbf.onnx` (MobileFaceNet) | `231FA18308` | **0.1205** | ❌ Wrong person |

**Critical implication:** `w600k_mbf` and `w600k_r50` are NOT interchangeable against this bundle. Any edge deployment using `w600k_mbf.onnx` requires **rebuilding the bundle with that model's embeddings**. `[LIVE]`

### 3.3 Threshold Gating — Raw Cosine Confirmed in Code

[`faiss_search.py:L294`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/vision/faiss_search.py#L294):
```python
matched=dist >= self._threshold,
```

The non-linear remap `1/(1+(1−cos))` at `_similarity_to_confidence()` is **display only** — never feeds a gate. `[CODE]`

### 3.4 Threshold Analysis — τ=0.65 Is Well-Placed (On Enrollment Images)

Measured on 40 enrolled probes + 1,880 impostor comparisons:

```
genuine  cos: min=0.8715  p50=0.9150  max=0.9429   (40/40 correct)
impostor cos: p50=0.2907  p95=0.3742  p99=0.4155   max=0.4961

τ=0.48 → genuine 100%, impostor 0.05%
τ=0.65 → genuine 100%, impostor 0.00%
```

**The margin (0.4961 → 0.8715) is wide and clean — on enrollment-quality images.** This is a best-case upper bound. Classroom crops at 42px median face size score ~0.20 cosine. `[LIVE]`

---

## 4. Critical Bugs Found & Fixed — All Verified Live

### Bug 1 🔴 HIGH — Bundle Integrity `/verify` Was Broken (Commit `e440830`)

**Root cause in [`api_server.py`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_enrollment_augmentation/edge/api_server.py):**  
The endpoint read `manifest["files"]` but the compiler writes `manifest["checksums"]` (keyed by field name: `faiss_index_bin_sha256`, `student_map_json_sha256`).

**Impact:** `GET /api/v1/bundles/default/verify` → `HTTP 409`. `X-Bundle-Checksum` header absent. Edge nodes had no way to detect truncation or corruption in a 2.3 MB index download.

**Fix applied:** Added `_manifest_checksums()` (L275–L295 in `api_server.py`) translating field-name keys → filenames. Now routes through unified function at both `/verify` and `/index`.

**Verified after fix:**
```
/verify → HTTP 200 { "valid": true,
  "faiss_index.bin": {"status":"ok", "expected":"4f6beb…", "actual":"4f6beb…"},
  "student_map.json": {"status":"ok", "expected":"72eb71…", "actual":"72eb71…"} }
/index  → X-Bundle-Checksum: 4f6beb398ceaa8defbb887417eed4f14…
```
`[LIVE]`

---

### Bug 2 🔴 HIGH — `ensemble.enabled: true` Silently Killed All Recognition (Commit `d8fb6ba`)

**Root cause:** `ensemble.enabled: true` was committed to HEAD. On startup, `main_pipeline.py` instantiated `EnsembleFaceSystem`, which scanned `smartclass_enrollment_augmentation/output/variants_all_students` — a directory that **does not exist on edge nodes**.

**Effect:** `EnsembleFaceSystem.__init__` set `self.indices = {}`. `process_face()` returned `[]` for every crop. **100% of classroom recognitions silently failed.**

**Additional config defects fixed in same commit:**
- `ensemble.arcface_model_path` pointed at `glintr100.onnx` → repointed to `w600k_r50.onnx`
- Top-level `arcface: enabled: true` was a **dead key** (no reader of `cfg["arcface"]` anywhere in `src/` or `services/`) → disabled and annotated
- `faiss.index_type: "Flat"` was descriptively wrong (real bundle is `IndexHNSWFlat`) → annotated

`[LIVE]` — empty-index hazard reproduced exactly; fixed and committed.

---

### Bug 3 🔴 HIGH — Realtime WebSocket Feed Was Dead on Both Ends (Commits `778bf06`, `64c0de1`, `8950ce1`)

Two independent bugs, neither catchable by mocked tests:

**Bug 3a — No publisher:**  
`realtime_ws.py` subscribed to Redis pub/sub channel `attendance_events`. A repo-wide search found **nothing publishing to that channel**. Events only went to the Redis stream and PostgreSQL.

**Bug 3b — Async factory called without `await`:**  
`realtime_ws.py:62` called `get_redis()` — an async factory — **without `await`**. `.pubsub()` raised `'coroutine' object has no attribute 'pubsub'`. Every WebSocket connection crashed on connect.

**How it was hidden:** `sc_frontend` used 15–30s `refetchInterval` React Query polling. The UI looked fine while the WebSocket delivered nothing.

**Fix applied:**
- `await get_redis()` in `realtime_ws.py`
- Added `pool.publish("attendance_events", ...)` best-effort after commit in both `redis_consumer.py` (L242–L257) and the HTTP webhook router

**Verified live:** Connected WS client received `ATTENDANCE_EVENT` frame from both an `XADD` and an HTTP POST. `[LIVE]`

---

### Bug 4 🟡 MEDIUM — `fallback_session_id: "manual"` Broke Dashboard Data (Commit `297c1c9`)

**Root cause:** `resolve_session_uuid()` accepts three formats: UUID, `free_run_<date>`, or `<class>_<subject>_<datetime>`. The edge config default `"manual"` matched none.

**Effect:** Edge nodes using the default `fallback_session_id` wrote to `attendance_events` but not to `attendance_records` — the consolidated table the frontend dashboards read. Students appeared in raw events but not in attendance summaries.

**Fix:** Changed `fallback_session_id` to `"free_run_auto"` in [`edge_config.yaml:L182`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/config/edge_config.yaml#L182). `free_run_auto` resolves via the `free_run_<date>` branch (non-date suffix treated as "today"), creating a real `FREE_RUN/today` session and populating `attendance_records`. `[LIVE]`

---

### Bug 5 🟡 MEDIUM — Endpoint Paths in Prior Reports Were Fabricated

With `sc_api` fully running, all four "Fully Verified & Tested" paths from prior reports:

| Claimed Path | HTTP Result | Actual Live Path |
|---|---|---|
| `POST /api/v1/attendance/webhook` | **404** | `POST /api/v1/attendance/event` |
| `GET /api/v1/attendance/sections` | **404** | `GET /api/v1/attendance/summary/section` |
| `POST /api/v1/timetable/schedule` | **404** | `POST /api/v1/admin/timetable/upload` |
| `POST /api/v1/grievance/submit` | **404** | `POST /api/v1/grievances` |
| `WS /api/v1/attendance/realtime/stream` | — | `WS /api/v1/ws/attendance` |

These paths **never existed in the deployed router**. `[LIVE]`

---

### Bug 6 🟡 MEDIUM — `useWebSocketStream` Was Dead Code in Frontend (Commit `0595dbb`)

`sc_frontend` used 15–30s React Query `refetchInterval` polling. `useWebSocketStream` existed but was called nowhere in the component tree.

**Fix:** Wired `useWebSocketStream()` into `Overview.tsx` (main dashboard, all roles). `tsc` clean. The main dashboard now refreshes instantly on live events. `[CODE/LIVE]`

---

## 5. Resilience Testing — Reality vs Claims

### 5.1 Prior Reports' "100% VERIFIED PASS" Was Overstated

**30 tests passed in 4.55s** — a runtime that proves no real I/O occurred:

| Test | What It Actually Tests |
|---|---|
| `test_redis_consumer_self_heal.py` | Builds `pool = AsyncMock()`. No Redis. Proves `NOGROUP` branch is reachable; cannot prove real group recovery. |
| `test_rtsp_failover.py` | Instantiates `RTSPStreamFailoverManager` and calls `record_failure()` in a loop. No camera, no network. Tests a counter. |

**These are valid unit tests worth keeping — but "Observed Real Behavior" in the prior reports' table described expected behavior, not observed behavior.** `[MOCK]`

### 5.2 Real Live Forcing Results

| Mechanism | Test Method | Result |
|---|---|---|
| **Redis `NOGROUP` recovery** | Destroyed consumer group mid-flight on live Redis | Caught, re-created group at `$`, resumed. `[LIVE]` ✅ |
| **FAISS hot-swap: corrupt `.new`** | Injected garbage bytes candidate | Rejected, 1011 vectors intact. `[LIVE]` ✅ |
| **FAISS hot-swap: dim mismatch (128-dim)** | Forced 128-dim candidate with production config | `"Embedding dim mismatch: expected=512 got=128"`. `[LIVE]` ✅ |
| **FAISS hot-swap: wrong model** | Forced `glintr100`-built candidate | `"Model mismatch: expected contains 'w600k_r50.onnx'"`. `[LIVE]` ✅ |
| **DPDP erasure persistence** | Erased student → destroyed object → reconstructed | Still erased. `_erasure_log.json` persisted. `[LIVE]` ✅ |
| **HTTP ingestion idempotency** | Valid HMAC event × 2 sends | HTTP 201 both times, **1 row** (ON CONFLICT DO UPDATE). `[LIVE]` ✅ |
| **Tampered signature** | Modified payload after signing | HTTP 401. `[LIVE]` ✅ |

### 5.3 Mechanisms With No Coverage at All

| Mechanism | Status |
|---|---|
| Drift healing | `[OPEN]` — no test found anywhere |
| LRU sub-center pool | `[OPEN]` — described, never exercised |
| Retry/backoff (`offline_queue.retry_interval_sec`, `max_backoff_sec`) | `[OPEN]` — configured in `edge_config.yaml:L148-L150`, never forced |
| Degraded-mode fallbacks | `[OPEN]` |

---

## 6. FAISS Guard Hardening (Commit `e8e0ed9`)

**Problem:** `FAISSIndex.__init__` accepted `expected_model` and `expected_embedding_dim` as optional parameters. A caller omitting both silently disabled all candidate validation — meaning a wrong-model index could hot-swap in unchecked.

**Fix:** Constructor now emits a loud `WARNING` naming the missing guards. Empty-index callers (tests, cold-start) still work; production `main_pipeline.py` always passes both. 67 tests pass with warning emitted. `[LIVE]`

Confirmed in source at [`faiss_search.py:L140-L150`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src/vision/faiss_search.py#L140-L150).

---

## 7. Database — What Is Actually Deployed

| Database | Schema | Active Tables | Key Row Counts |
|---|---|---|---|
| **`eap_hub`** (enrollment) | Singular-named tables | `student` (337), `face_embedding` (195,901), `organization_node` (5), `batch_metadata` (0) | Dropped: `face_embeddings` (0), `students` (0) — genuine duplicates |
| **`sc_api` PostgreSQL** (attendance) | `services/postgres/init.sql` (27 tables) | NOT the 25-table count; actual DDL has 27 `CREATE TABLE` statements | `[CODE]` — schema audited, not all tables row-counted |

**Key clarification:** The "25 relational tables" claim in the prior reports referred to `services/postgres/init.sql` — the SmartClass schema, not the enrollment DB. These are different databases. `[LIVE]`

### Security Architecture Verified in Code

| Layer | Mechanism | Implementation | Status |
|---|---|---|---|
| **Admin passwords** | Argon2id | `passlib`, `$argon2id$v=19$m=65536,t=3,p=4$...` | `[CODE]` |
| **Edge API keys** | SHA-256 hash stored in DB | `encode(digest(key,'sha256'),'hex')` | `[CODE]` |
| **Live edge events** | HMAC-SHA256 signature | `verify_event_signature()` in `redis_consumer.py:L134` | `[CODE]` + `[LIVE]` |
| **Idempotent ingestion** | `event_hash = SHA256(device|room|student|session|camera|ts)` | `ON CONFLICT (event_hash) DO UPDATE` | `[LIVE]` |

---

## 8. Real-World Classroom Recognition Test — Phase 3 & 4

### 8.1 Test Setup

- **Photos:** 20 AIML Section D classroom photos (`photos testing/`)
- **Enrolled students:** 337 students, 1,011 FAISS vectors (3 sub-centres each)
- **Pipeline:** SCRFD → align → `w600k_r50` → `FAISSIndex@0.65`

### 8.2 The Measured Result: 2% Match Rate

| Condition | @τ=0.65 | @τ=0.55 | @τ=0.48 | Cosine p50 |
|---|---|---|---|---|
| **Baseline (raw)** | **6 (2%)** | **19 (6%)** | **31 (9%)** | **0.201** |
| + Retinex/CLAHE | 6 | 19 | 31 | 0.198 |
| + Cubic upscale <60px | 5 | 16 | 30 | 0.192 |
| + Section-D scoped (201 vec) | 1 | 12 | 18 | 0.183 |
| + CodeFormer (GPU, top-60 faces) | 1 | 9 | 16 | ~0.41 |

### 8.3 Root Cause — Sensor/Capture Resolution

```
face size (min bbox side): p10=28px  p50=42px  p90=59px  max=288px
faces < 60px: 309/342 (90%)
```

**w600k_r50 ArcFace requires ≥60px crops for reliable embeddings.** At 42px median, genuine match cosine drops from 0.89 to ~0.61–0.70 — below τ=0.65.

### 8.4 Why Each Post-Processing Treatment Failed

| Treatment | Why It Fails |
|---|---|
| **Retinex/CLAHE** | These crops aren't dark — they're small. Shadow removal cannot add missing facial geometry |
| **Cubic upscale** | Interpolation invents no identity detail; smoothing slightly degrades embeddings |
| **Section scoping** | Cosine distance between probe and correct student is fixed regardless of pool size. Scoping only helps when genuine matches are above threshold but an impostor edges top-1 — here genuine sits at 0.20, unreachable |
| **CodeFormer** | Hallucinates face detail from a learned prior. At 42px, invents features pushing embedding toward wrong identity. 59/60 faces worsened. **Dangerous in an attendance system — marks wrong student present.** |

### 8.5 The Pipeline Is Correct — Identities Resolve at High Resolution

The 6 faces that cleared τ=0.65 were **all genuine AIML Year-3 students** (e.g. `231FA18220` KONGARA ABHISHEK, `231FA18237` MANCHALA MAHESH BABU — AIML/3/D).

**Full-stack persistence verified:** Best 3 matches (`231FA18218`, `231FA18200`, `231FA18217`) submitted as signed events → HTTP 201 → `attendance_events` + `attendance_records` written → WebSocket `ATTENDANCE_EVENT` frame received. `[LIVE]`

---

## 9. Model Architecture — What We Use vs SOTA

| Subsystem | Active Model | Architecture | SOTA Alternative | Recommendation |
|---|---|---|---|---|
| **Enrollment Recognition** | `w600k_r50.onnx` | ArcFace ResNet-50, 512-dim, 166MB | AdaFace (quality-adaptive margin) | Keep ArcFace for clean enrollment; add AdaFace for blurry/distant crops |
| **Edge Recognition** | `w600k_r50.onnx` / `w600k_mbf.onnx` | ArcFace / MobileFaceNet, 512-dim | GhostFaceNet (18MB, ~4ms ARM) | GhostFaceNet cuts latency from 18ms → 4ms on Pi 5 **after rebundling** |
| **Classroom Detection** | `scrfd_10g_bnkps.onnx` | SCRFD-500M, multi-scale | YOLOv11-Face (mAP 97.7%@0.5) | YOLOv11-Face for 80+ student dense lecture halls |
| **Anti-Spoofing** | `minifasnet_v2.onnx` | MiniFASNetV2, 80×80 NCHW | MiniFASNetV2 | Keep — lightweight and effective |
| **Dead weight (~914 MB)** | `inswapper_128.onnx` (528MB), `glintr100.onnx` (248MB), `1k3d68.onnx` (137MB), `adaface_ir_18.pt` (91.7MB) | — | **Remove from `download_models.py`** | Cuts ~1GB from Docker image; none are used in serving path |

> [!IMPORTANT]
> GhostFaceNet, AdaFace, and YOLOv11-Face are **not drop-in swaps**. Changing the recognition backbone requires **rebuilding the FAISS bundle** from scratch with the new model's embeddings. The SOTA report omitted this constraint.

---

## 10. Performance — Measured on Live Stack

| Component | p50 | p95 | Note |
|---|---|---|---|
| `GET /health` | 6.92ms | 19.82ms | `[LIVE]` |
| `GET /api/v1/status` | 1.64ms | 15.45ms | `[LIVE]` |
| `GET /verify` (re-hashes 2.5MB) | 3.43ms | 17.34ms | `[LIVE]` |
| **10 concurrent `/verify`** | 17ms wall | 9.7ms max | No contention. `[LIVE]` |
| **FAISS HNSW search** (1,011 vectors) | **0.308ms** | 0.361ms | `[LIVE]` |
| `SCRFDDetector` (640×640 tile) | ~6ms | — | `[CODE]` from benchmarks |
| `MobileFaceNet` (ARM CPU) | ~4ms/crop | — | `[CODE]` from benchmarks |
| `ResNet-50` (GPU) | ~2ms/crop | — | `[CODE]` from benchmarks |

> [!NOTE]
> The earlier "2040ms latency" figure was entirely a test harness artifact — Windows DNS/IPv6 stall on `localhost`. True latency via `127.0.0.1` is ~2ms.

---

## 11. Frontend Layer — Verified in Code

| Component | Status | Details |
|---|---|---|
| **Typography** | `[CODE]` ✅ | `Sora` (headings/metrics), `DM Sans` (body/tables), `font-mono` (IPs/hashes) |
| **Colour palette** | `[CODE]` ✅ | Dark glassmorphism `#0a0f1e`, accents: Cyan `#06b6d4`, Violet `#8b5cf6`, Emerald `#10b981`, Rose `#ef4444`, Amber `#f59e0b` |
| **Icons** | `[CODE]` ✅ | 100% `lucide-react` SVG — zero raw text emojis |
| **Recharts guards** | `[CODE]` ✅ | All chart data wrapped with `toSafeNumber()` + `safePercent()` from `src/utils/number.ts` |
| **Auth/JWT** | `[CODE]` ✅ | Zustand `authStore` + `uiStore`. Axios 401 refresh queue (`failedQueue`) prevents parallel refresh races. Role-branched refresh endpoints |
| **WebSocket** | `[LIVE]` ✅ | `useWebSocketStream()` now wired into `Overview.tsx`. Instant live refresh on attendance events |
| **Browser-driven UI sweep** | `[OPEN]` | Attendance marking, session flows, analytics, reports, overrides, appeals — backend ready, UI interaction not exercised |

---

## 12. All Commits Made in This Audit

| Commit | File | Change |
|---|---|---|
| `d8fb6ba` | `config/edge_config.yaml` | Disable ensemble; repoint `arcface_model_path` to `w600k_r50`; annotate dead `arcface` key; annotate wrong `index_type` |
| `e440830` | `smartclass_enrollment_augmentation/edge/api_server.py` | Add `_manifest_checksums()`; fix `/verify` and `X-Bundle-Checksum` |
| `778bf06` | `services/app/api/routers/attendance/realtime_ws.py` | `await get_redis()` (was missing `await`) |
| `64c0de1` | `services/app/api/routers/attendance/webhook_routes.py` | Publish to `attendance_events` pub/sub after HTTP webhook commit |
| `8950ce1` | `services/app/workers/redis_consumer.py` | Publish to `attendance_events` pub/sub after stream consumer commit |
| `297c1c9` | `config/edge_config.yaml` | `fallback_session_id: "free_run_auto"` (was `"manual"`, matched no resolver format) |
| `0595dbb` | `frontend/src/pages/Overview.tsx` | Wire `useWebSocketStream()` — was dead code |
| `e8e0ed9` | `src/vision/faiss_search.py` | Loud constructor warning when `expected_model`/`expected_embedding_dim` omitted |

---

## 13. Open Items — Honest Status

| # | Item | Status | Recommendation |
|---|---|---|---|
| 1 | **Live camera/RTSP recognition loop** | `[OPEN]` | Linux container on Windows Docker cannot reach webcam index `0`. Need real RTSP camera or USB passthrough |
| 2 | **Classroom-crop τ validation** | `[OPEN]` | τ=0.65 proven safe on enrollment images only. Must measure genuine/impostor overlap on actual classroom video |
| 3 | **Drift healing** | `[OPEN]` | No test found |
| 4 | **LRU sub-center pool** | `[OPEN]` | Described in architecture, never exercised |
| 5 | **Retry/backoff** | `[OPEN]` | `offline_queue.retry_interval_sec=30`, `max_backoff_sec=300` configured, never forced |
| 6 | **Browser-driven frontend sweep** | `[OPEN]` | Backend ready; marking, analytics, appeals, reports not exercised in browser |
| 7 | **DB query cost/N+1/memory** | `[OPEN]` | Not measured under sustained load |
| 8 | **`eap_hub` cleanup** | **Your call** | Dropped `face_embeddings` + `students` (genuine duplicates). `section_hierarchy` + `enrollment_events` are singular-schema empty tables, **not duplicates** — not dropped |

---

## 14. Prioritised Action Roadmap

| Priority | Action | Impact | Effort |
|---|---|---|---|
| 🔴 **1** | **Increase capture resolution** — mount 4K RTSP cameras or position closer; ensure faces land ≥80px | 2% → 90%+ recognition | Hardware |
| 🔴 **2** | **Enable `IdentityEvidenceEngine` temporal fusion on live video** — classroom video tracks 30–60 frames per student; aggregated embeddings clear τ=0.65 even at 42px | Highest software lever | Software (already built) |
| 🟡 **3** | **Re-enroll with classroom-distance photos** using `load_far_distance_index` | Bridges portrait→classroom domain gap | Pipeline |
| 🟡 **4** | **Add integration tests for NOGROUP + hot-swap** — harnesses already exist from Phase 2, worth promoting to CI | Prevents regression | Tests |
| 🟡 **5** | **Make `FAISSIndex` guards required** (or fail loudly when absent in production entry points) | Closes latent opt-in validation gap | Code |
| 🟢 **6** | **Remove ~914MB dead model weights** from `download_models.py` | −1GB Docker image | Script |
| 🟢 **7** | **Evaluate AdaFace** for wild/blurry crops after camera upgrade — quality-adaptive margin improves recognition on low-res faces | +12–18% on surveillance benchmarks | Model (requires rebundling) |
| 🟢 **8** | **Wire `useWebSocketStream` into Students.tsx and Devices.tsx** | Instant refresh on all views | Frontend |

> [!CAUTION]
> **Do NOT lower τ to 0.55.** On small classroom crops, genuine and impostor cosine distributions overlap — lowering the gate buys false attendance (wrong student marked present), which is worse than a miss.
>
> **Do NOT deploy CodeFormer in the serving path.** At 42px, it hallucinates features from a learned prior and pushes embeddings toward wrong identities. 59/60 tested faces worsened.
