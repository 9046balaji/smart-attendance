# SmartClass EAP — Production Readiness Report

**Scope:** `smartclass_enrollment_augmentation/edge/`, `hub/`, `utils/` audit → fixes → full Docker GPU end-to-end → real-classroom evaluation
**Date:** 2026-08-22
**Hardware:** NVIDIA GeForce RTX 4050 Laptop (6 GB), driver 591.86, CUDA via `onnxruntime-gpu` 1.19.0
**Verdict:** **Enrollment pipeline is production-ready. Classroom recognition is not — and the blocker is camera capture, not the pipeline.**

---

## 1. Headline result

Two measurements matter, and they say opposite things. Both are real.

| Test | Result | What it proves |
|---|---|---|
| **Rank-1 self-recognition** (337 enrollment portraits vs compiled bundle) | **337/337 = 100.00%**, mean cosine **0.9455**, min **0.8951** | The enrollment pipeline, embeddings, and FAISS bundle are **correct** |
| **Real classroom photos** (20 photos, 342 detected faces) | **32/342 = 9.4%** reach the pipeline's own identity floor (cosine ≥ 0.48) | Live capture quality is **far** below what recognition needs |

The gap between these two numbers is **not** an enrollment defect. Section 6 shows it is almost entirely explained by face pixel size in the classroom photos.

---

## 2. What the previous real-photo test was actually measuring

`test_photos_testing_real.py` reported **198/342 recognized (57.9%)** at what it calls a "Strict Score Threshold" of 0.55. That number is wrong, and the reason is a silent attribute fallback.

```python
score = float(getattr(res, "score", getattr(res, "confidence", 0.0)))
```

`SearchResult` has no `.score` attribute. It has `.cosine_similarity` and `.confidence`. So `getattr` silently falls through to **`.confidence`**, which `src/vision/faiss_search.py` defines as:

```python
cosine_distance = max(0.0, 1.0 - similarity)
return 1.0 / (1.0 + cosine_distance)
```

That is a monotonic but heavily compressed remap:

| true cosine | reported "score" |
|---|---|
| 0.00 | 0.500 |
| **0.18** | **0.550**  ← the "strict" gate |
| 0.48 | 0.658 |
| 1.00 | 1.000 |

**Thresholding `confidence` at 0.55 is thresholding cosine at 0.182.** For ArcFace-family embeddings that is close to the noise floor — unrelated faces routinely score 0.10–0.20. This is why every one of the 144 "NOT FOUND" faces landed in the band 0.50–0.55 with a maximum of *exactly* 0.550, and every "FOUND" face started at *exactly* 0.550: the metric had almost no discriminative power at that operating point.

**Consequence:** the 198 "green" matches were not verified identifications. At the pipeline's own 0.48 identity threshold, only **32** faces qualify.

I added `evaluate_real_photos_cosine.py`, which reports raw cosine so the operating point is explicit.

> ⚠️ **This is the single most important finding in this report.** Any attendance decision made on the old 0.55 "confidence" gate is unsafe — it will mark students present on near-noise matches.

---

## 3. Docker end-to-end run (GPU)

GPU is granted through the compose `deploy.resources.reservations.devices` block — **`docker compose run` rejects a `--gpus` flag**, it is not needed and not supported there. Verified inside the container:

```
nvidia-smi     : GPU 0: NVIDIA GeForce RTX 4050 Laptop GPU
ORT providers  : ['TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider']
session        : ['CUDAExecutionProvider', 'CPUExecutionProvider']   (w600k_r50.onnx)
```

**Command actually used:**
```bash
docker compose up -d hub-db model-cache edge-api monitoring
docker compose run --rm enrollment enroll.py \
    --input /input/students_test.csv \
    --output /output/faiss_bundle \
    --gpu
```

**Result:**

```
EAP ENROLLMENT COMPLETE
  Students processed   : 360
  Successfully enrolled: 337
  Failed (detection)   : 23
  Failed (other)       : 0
  Low variant alerts   : 0
  Variant accept rate  : 98.6%
  Avg variants/student : 44.7
  Duration             : 5m 51s
exit code 0
```

**Bundle integrity:**

| Check | Value |
|---|---|
| manifest `index_type` | `IndexHNSWFlat` |
| actual class read back from disk | `IndexHNSWFlat` ✅ match |
| vectors | 1011 (337 students × 3 sub-centers) |
| `degraded_stages` | `[]` |
| `fully_activated` | `true` |
| `low_variant_count` | 0 |

**Stage activation — nothing silently degraded:**

| Stage | State |
|---|---|
| `tier1_classical` | ACTIVE |
| `tier2_pose` | ACTIVE |
| `quality_guardrail` | ACTIVE |
| `liveness_minifasnet` | ACTIVE |
| `background_compositor` | off (config — needs operator photos) |
| `restoration` | off (config — dependency uninstallable, §5) |
| `cvlface_secondary` | off (config — weights unavailable) |
| `tier2_3ddfa` | off (config) |

Tier-2 and the quality guardrail were **dead before this session** (§4, DOCKER-1). Restoring them raised variants per student from ~21 to **44.7**.

---

## 4. Defects found and fixed

Severity: 🔴 critical (silent wrong data / security) · 🟠 major (feature non-functional) · 🟡 minor (correctness/clarity)

### Docker image

**🔴 DOCKER-1 — MediaPipe could not load; two stages silently disabled**
`Failed to load MediaPipe Face Landmarker: libGLESv2.so.2: cannot open shared object file`. The runtime layer installed `libgl1`, `libegl1`, `libopengl0` but not `libgles2`. MediaPipe's `FaceLandmarker` `dlopen()`s `libGLESv2.so.2` at construction. Without it, **Tier-2 pose synthesis and the quality guardrail both disabled themselves** while enrollment still reported success.
*Fix:* added `libgles2` to `Dockerfile.base`, `Dockerfile.enrollment`, `Dockerfile.enrollment.ci`. Verified: landmarker loads, both stages ACTIVE, variants 21 → 44.7.

**🟠 DOCKER-2 — audit pseudonymisation ran unkeyed**
`EAP_AUDIT_PSEUDONYM_KEY` existed in `.env.example` but was never passed through `docker-compose.yml`. Every containerised run logged the warning *"Audit pseudonymization is UNKEYED"*. Student IDs (`221FA18101`) are a small structured space — unkeyed SHA-256 is reversible by enumeration in seconds, so the DPDP pseudonymisation was providing no protection.
*Fix:* wired `EAP_AUDIT_PSEUDONYM_KEY` into the enrollment service environment.

### `edge/`

**🟠 EDGE-1 — `hnsw_sq8` index could never be built**
```python
faiss.IndexHNSWSQ(quantizer, 512, faiss.ScalarQuantizer.QT_8bit, hnsw_M)
```
Not a valid overload — the real signature is `(d, qtype, M, metric)`, and it takes no quantizer object. It also needs `train()` before the first `add()`. The documented *"75% memory reduction"* option raised `TypeError` on construction.
*Fix:* corrected the constructor, restructured `compile_edge_bundle` to collect vectors and then `train()` + batch-`add()`. Verified building, training, and searching a real bundle.

**🟠 EDGE-2 — bundle manifest recorded no index metadata**
An edge node could not tell `IndexHNSWFlat` from `IndexFlatIP`, and had no `efSearch` value — so it had no basis for reproducing the intended recall.
*Fix:* manifest now carries `index.type`, `metric`, `dim`, `hnsw_M`, `hnsw_efConstruction`, `hnsw_efSearch`. Test asserts the recorded type equals what FAISS reads back off disk.

**🟠 EDGE-3 — the "Edge Bundle Server" served no bundles**
`edge/api_server.py` was 13 lines: `/health` and `/api/v1/status` returning static JSON. Meanwhile compose mounts `faiss-bundles:/output/faiss_bundle:ro` into it — a volume nothing read. (This stub is also why a main-system route test saw 2 routes instead of 165.)
*Fix:* implemented a real server — `GET /api/v1/bundles`, `/{id}/manifest`, `/{id}/student_map`, `/{id}/index` (with `X-Bundle-Checksum`), `/{id}/verify` (re-hashes against the manifest). Path-traversal guard: strict id regex plus a resolved-path containment check that also defeats a planted symlink. Verified live against the running container.

**🟠 EDGE-4 — `torch.load` without `weights_only`**
`neural_adapter.py` loaded per-camera checkpoints with unrestricted pickle. An attacker able to drop a file in `./edge_adapters/` gets arbitrary code execution on the next camera restart.
*Fix:* `weights_only=True`.

**🟡 EDGE-5 — "hard negative mining" was uniformly random**
The docstring promised *"Negative: Nearest enrolled template from a different student"*; the code picked a random student. Random negatives are trivially separable, so the triplet loss saturates near zero and the adapter learns nothing.
*Fix:* implemented actual nearest-impostor mining.

**🟡 EDGE-6 — model registry mislabelled**
`"adaface_ir18"` → `w600k_mbf.onnx`, sourced to the AdaFace repo. Those weights are InsightFace's MobileFaceNet (WebFace600K). Points operators at the wrong architecture and repo.
*Fix:* renamed to `mobilefacenet_w600k` with the correct source.

### `hub/`

**🔴 HUB-1 — drift healer could deactivate healthy embeddings**
`_deactivate_outlier_embeddings` took DBSCAN outlier *positions* from one query and indexed positionally into a **second query with a different `ORDER BY`**. `get_active_embedding_rows_for_target` ordered by `(student_id, session_version)`; the healer re-queried by `(session_version, id)`. Since all enrollment rows share `session_version=1`, the first ordering was DB-arbitrary — the two only coincide by luck. Under `--auto-heal` (documented for nightly cron) this **silently deactivates good embeddings and leaves the drifted ones active**, corrupting a student's template.
*Fix:* `get_active_embedding_rows_for_target` now returns the primary key and orders deterministically; the healer targets rows by `id` via a new `deactivate_embeddings_by_id`. Ids stay native (UUID on Postgres) — never coerced. Refuses to act at all if rows arrive without ids.

**🔴 HUB-2 — re-enrollment appended duplicates forever**
Every re-run inserted a **full new set** of variant rows at `session_version=1` with nothing superseding. Measured on the live hub: **396.7 active rows per student** where ~45 was correct — roughly 8 accumulated runs, 133,698 stale rows. With `aggregation_mode="all"` that 8× bloat would flow straight into the edge index.
*Fix:* `add_face_embeddings(..., supersede_existing=True)` deactivates prior active rows **at the same `session_version`** before inserting. Other session versions are untouched, so the designed temporal versioning (v1 initial, v2 six-month update) still works.
*Verified on the live DB:* active rows **396.7 → 45.7 per student**; 133,698 rows correctly marked inactive.

**🟠 HUB-3 — the LRU sub-center pool could never promote a candidate**
```python
buffer_key = f"{student_id}_{hash(candidate_vector.tobytes()) % 10**8}"
```
Keyed on the **exact bytes** of the embedding. Two sightings of the same face on different days are never bit-identical, so every observation created a fresh buffer entry, `consecutive_days` never exceeded 1, and the 5-day stability gate was unreachable. The entire P2-1 promotion path was dead code.
*Fix:* candidates now match by cosine similarity against buffered entries (`stability_threshold`), with a monotonic slot id never derived from vector contents. The stored vector updates to the latest sighting so a promoted slot reflects the current appearance.

**🟠 HUB-4 — the pool was not wired to the database at all**
`LRUSubCenterPool` called `get_active_embeddings_for_student`, `insert_pool_embedding`, and `deactivate_pool_slot` — **none of which existed** on `DatabaseManager`. `FaceEmbedding` also lacked the `slot_type` / `slot_index` / `match_count` / `last_matched_at` columns the module's own docstring says to add. Every call would have hit `AttributeError`, been swallowed by the `except Exception` in `_get_student_pool`, and returned `"no_pool_found"`. It was only ever exercised against mocks.
*Fix:* added the four columns + index to the ORM; implemented the three DAO methods plus `record_slot_match` (without which every slot scores zero and LRU eviction is arbitrary); `deactivate_pool_slot` refuses `slot_index=0` unconditionally so the locked anchor is unreachable through eviction. Added `_ensure_pool_columns()` using `ADD COLUMN IF NOT EXISTS` — `create_all()` adds missing *tables* but never missing *columns*, so an existing hub would otherwise stay broken.
*Verified on the live DB:* all four columns present on the pre-existing `face_embedding` table after restart.

### `pipeline/` · `utils/`

**🔴 PIPE-1 — failed students were unrecoverable**
23 of 360 students failed detection. `manual_review_queue.csv` contained **0 rows**, and no log line named them. Failures went only to `audit.log_enrollment_failed()`, which **pseudonymises the student id by design** for DPDP compliance. The operator therefore had no way to learn who needed re-photographing.
*Fix:* every non-enrolled student is now written to the review queue with a reason (`detection_failed`, `source_quality`, `no_valid_variants`, `unexpected_error`).
*Verified end-to-end:* **23 rows now written**, e.g.
```
231FA18183  detection_failed: Source image rejected: low_detection_confidence
231FA18285  detection_failed: Source image rejected: extreme_pitch_down (confidence=0.77)
```

**🟡 UTIL-1 — report threshold hardcoded**
`generate_enrollment_report` flagged students at a literal `< 10`, independent of `pipeline.min_valid_variants`. Two dead statements (`min(...)`/`max(...)` with results discarded).
*Fix:* threshold is a parameter passed from config; dead statements removed.

**🟡 CONFIG-1 — misleading recognizer comment**
`embedding.backend: "mobilefacenet"` was commented *"Edge-safe MobileFaceNet ONNX model"*, but the backend **class** loads whatever `models.recognizer` points at — currently `w600k_r50.onnx` (ResNet-50, 166 MB), not `w600k_mbf.onnx` (13 MB). ResNet-50 is a defensible accuracy-first choice for offline enrollment, but the comment misstated what runs, and it dominates runtime (§7).
*Fix:* comment corrected to state what is actually loaded and the trade-off.

---

## 5. Corrections to earlier claims — including my own

**`codeformer-pytorch` does not exist on PyPI.** `requirements.txt` documented `pip install codeformer-pytorch basicsr facexlib` to enable restoration. Verified in-container: `ERROR: No matching distribution found for codeformer-pytorch`. The remaining route, `basicsr==1.4.2`, imports `torchvision.transforms.functional_tensor`, removed in torchvision 0.17. **Neither documented line installs on a current stack.** `torch==2.4.1+cu121` itself installs fine, and `models/codeformer.pth` (376 MB) ships.
*Action:* corrected the requirements note; set `restoration.enabled: false` with an explanation. Leaving it `true` in an image without a working CodeFormer import makes enrollment abort on the stage-activation gate — correct behaviour, but a config that promises what the image cannot deliver.

**`compositor.enabled` set to `false`.** It needs operator-supplied Vignan classroom photographs in `assets/classroom_refs/`. I cannot fabricate these. Left off with a comment; turn it on after populating the directory.

**I withdrew my own `batch_chunk_size` recommendation.** I had called raising it *"likely the single biggest win."* Measured: chunk 2 → 10.6 s, 4 → 28.4 s, 6 → 11.2 s, 8 → 51.7 s. Non-monotonic and noisy — GPU memory pressure, not a batch-size trend. Reverted to the original 4. The real bottleneck is §7, which the profiler identifies directly.

**Earlier audit findings I got wrong** (carried forward for the record): `hub/models.py` is *not* orphaned (relative imports fooled the scan); `edge_compiler` *does* set `efSearch`; `checkpoint_manager` does *not* swallow exceptions (it re-raises after tmp cleanup); the CVLFace problem is an incomplete download, not upstream packaging.

---

## 6. Why real classroom recognition fails — the actual cause

342 faces detected across 20 photos. True cosine against the bundle:

```
mean 0.2483   p05 0.1215   p50 0.1998   p75 0.2970   p95 0.5591   max 0.7063
```

**Acceptance by gate:**

| cosine gate | accepted | |
|---|---|---|
| ≥ 0.20 | 169/342 (49.4%) | ← what the old test effectively used |
| ≥ 0.35 | 62/342 (18.1%) | |
| ≥ 0.48 | **32/342 (9.4%)** | ← the pipeline's own identity floor |
| ≥ 0.55 | 20/342 (5.8%) | |

**The driver is face pixel size — and it is decisive:**

| face size | faces | mean cosine | ≥ 0.48 |
|---|---|---|---|
| < 40 px | 150 (44%) | 0.1612 | **0.0%** |
| 40–60 px | 159 (46%) | 0.2768 | 6.9% |
| **60–80 px** | 30 (9%) | **0.5046** | **63.3%** |
| 80–120 px | 1 | 0.3008 | 0.0% |
| **> 120 px** | 2 | **0.6518** | **100.0%** |

**90% of detected faces are under 60 px.** The recognizer takes a 112×112 crop — a 40 px face upscaled to 112 carries no real identity detail. Below 60 px recognition is essentially impossible; at or above 60 px it works (63–100%).

Per-photo, the same pattern:

| photo group | photos | faces | recognized (old gate) |
|---|---|---|---|
| ≤ 16 faces (closer framing) | 12 | 125 | 84.0% |
| > 16 faces (wide shots) | 8 | 217 | 42.9% |

**Conclusion: this is a capture problem, not a model or enrollment problem.** The 100% rank-1 control (§1) proves the bundle discriminates perfectly when given adequate pixels. The fix is camera placement and sensor resolution — no amount of threshold tuning or model swapping recovers detail that was never captured.

---

## 7. Performance profile (360 students, RTX 4050)

From `telemetry_profile.json`:

| stage | total ms | % wall | mean ms | p95 ms |
|---|---|---|---|---|
| **`gpu_batch_validate`** | **340,596** | **87.8%** | 3,784 | 6,295 |
| `preprocess_quality` | 16,945 | 4.4% | 47.1 | 25.9 |
| `hub_db_write` | 9,521 | 2.5% | 28.2 | 38.4 |
| `tier2_augment` | 3,405 | 0.9% | 10.1 | 10.5 |
| `tier1_augment` | 1,967 | 0.5% | 5.8 | 6.5 |
| `subcenter_aggregate` | 451 | 0.1% | 1.3 | 1.6 |

Throughput **0.93 students/sec**. Extrapolated: ~3 hours for 10,000 students.

`gpu_batch_validate` — embedding ~45 variants per student through ResNet-50 — is the only stage worth optimising. Its `max_ms` of 31,307 on the first chunk is `cudnn_conv_algo_search: EXHAUSTIVE` warm-up.

---

## 8. Recommendations

### P0 — do before any attendance decisions

1. **Stop using `confidence` as the match gate.** Threshold `cosine_similarity` (or `SearchResult.matched`, which already compares cosine correctly). Fix the `getattr(res, "score", ...)` fallback in `test_photos_testing_real.py` — a missing attribute should raise, not silently degrade to a different metric.
2. **Fix classroom capture.** Target **≥ 80 px** inter-ocular face size at the back row. Options: higher-resolution camera, tighter framing, or two cameras covering half the room each. This is the single highest-value change in the whole system.
3. **Re-photograph the 23 queued students** — now listed in `manual_review_queue.csv` with reasons (mostly `low_detection_confidence`, one `extreme_pitch_down`).
4. **Set `EAP_AUDIT_PSEUDONYM_KEY`** in `.env` to a real secret before any run holding real student data.

### P1 — measurement and safety

5. **Calibrate the operating threshold on real data.** With a labelled subset, compute the ROC and pick a cosine threshold at your acceptable false-accept rate. `identity_check_threshold: 0.48` is documented as FAR=1e-5 calibrated, but that was for enrollment-quality crops, not classroom crops.
6. **Pin `revision=<commit-sha>` on every CVLFace `from_pretrained`.** `hub/cvlface_validator.py` uses `trust_remote_code=True` in five places with no pin — the HF repo can change executable code at any time.
7. **Persist the LRU candidate buffer.** It is in-memory only, so a 5-day stability window cannot survive a process restart. The keying is fixed (HUB-3) and the DAO now exists (HUB-4), but this remains before P2-1 is deployable.
8. **Call `record_slot_match()` on every successful recognition** to give LRU eviction a real signal.

### P2 — performance and capability

9. **Try `cudnn_conv_algo_search: HEURISTIC`** to cut the 31 s first-chunk warm-up.
10. **Evaluate `w600k_mbf.onnx` for variant validation.** ~27× less compute than ResNet-50 against the 87.8% bottleneck. Measure the accuracy cost on your own data before switching — enrollment is offline, so ResNet-50 remains defensible.
11. **Investigate the ONNX shape warning.** `Expected shape from model of {1,512} does not match actual shape of {182,512}` — the graph declares a static batch dim on the output while the input is dynamic. Benign, but it may block optimisations and it floods the logs.
12. **Enable restoration** by vendoring the CodeFormer arch from `github.com/sczhou/CodeFormer` (weights already present).
13. **Populate `assets/classroom_refs/`** and re-enable the compositor — training on real classroom backgrounds directly targets the domain gap in §6.

### New features worth building

14. **A far-distance enrollment index.** `faiss_search.py` already has `load_far_distance_index()`. Enrolling deliberately downscaled variants (40–60 px) would give small classroom faces something in-domain to match against — the most direct software mitigation for §6.
15. **Per-photo quality gate at inference.** Reject a frame whose median face is under ~60 px and ask for a re-capture, rather than silently producing low-confidence attendance.
16. **Wire the edge bundle server into a node pull loop** — `/verify` before download, `X-Bundle-Checksum` after, so nodes self-heal from a corrupt bundle.
17. **Expose the drift healer as a scheduled job** now that HUB-1 makes `--auto-heal` safe.

---

## 9. Test and verification status

| | |
|---|---|
| EAP unit/integration tests | **256 passed, 1 skipped** |
| `ruff` lint | **clean** |
| New regression tests this session | **+36** (`test_edge_hub_fixes.py` 32, review-queue routing 4) |
| Docker E2E, 360 students, GPU | **exit 0**, 337 enrolled, 0 degraded stages |
| Manifest index type vs on-disk class | **match** |
| Rank-1 self-recognition | **100.00%** (337/337) |
| Re-enrollment idempotency | **verified on live DB** (396.7 → 45.7 rows/student) |
| Pool column migration | **verified on live DB** |
| Edge bundle server | **verified live**, traversal attempts rejected |

**Files changed:** 26 files, +1,458 / −125.

**New tools added:**
- `evaluate_real_photos_cosine.py` — real-photo evaluation on true cosine, with face-size breakdown
- `verify_enrollment_rank1.py` — rank-1 control test isolating enrollment quality from capture quality

---

## 10. Known gaps not fixed

| Gap | Why |
|---|---|
| CVLFace secondary validator | Weights (~350 MB) stall at 0 bytes in this environment; small `.py` files download fine. Code path is correct and will work once weights land. |
| Face restoration | No installable CodeFormer arch package exists (§5). Requires vendoring. |
| Background compositor | Needs real Vignan classroom photographs — operator data, cannot be fabricated. |
| LRU buffer persistence | In-memory only; noted as P1-7. |
| Classroom capture resolution | Hardware/placement change — outside the codebase. |
