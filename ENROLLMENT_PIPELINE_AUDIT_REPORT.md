# SmartClass — Enrollment Augmentation Pipeline (EAP) Audit Report

**Audit date:** 21 August 2026
**Scope:** `smartclass_enrollment_augmentation/` — the student enrollment subsystem: photo intake → quality/liveness gating → augmentation → embedding extraction → identity validation → FAISS bundle compilation → Hub DB persistence → edge bundle compilation.
**Size:** 91 Python files · 26,034 lines · 129 classes · 178 module-level functions

**Status legend:** ✅ Working · ⚠️ Partial / Degraded · ❌ Broken · 🔲 Untested · 🔴 Critical · 💡 Improvement

---

## 1. Evidence base

This audit was performed by **executing the pipeline**, not only by reading it.

| Check | Method | Result |
|---|---|---|
| Test suite | `pytest tests/` | **178 passed, 1 skipped** in 12.4s |
| Live pipeline run | `python enroll.py --input <3 students> --profile` | Completed — bundle produced |
| Prior production run | `output/master_faiss_bundle/` telemetry | **360 students → 337 enrolled**, 105s, 3.43 students/sec |
| GPU | ONNX Runtime provider log | `CUDAExecutionProvider` **active** |
| FAISS index | `faiss.read_index()` on the built bundle | `IndexHNSWFlat`, 1011 vectors, d=512 |
| MediaPipe | Direct `FaceMesh` construction | ❌ **Fails** — protobuf incompatibility |
| CVLFace validator | Runtime load attempt | ❌ **Fails** — missing dependency |
| Model weights | `ls models/` | 1.6 GB present; ~957 MB unused |
| Secrets | `git ls-files`, credential grep | `.env` untracked ✅, no hardcoded creds in code ✅ |
| Input data | `photos/sec-{a..e}` | 362 real student photos, 5 manifests |

---

## 2. Architecture — as designed vs as running

### 2.1 Intended pipeline (from README + code)

```
[ Raw Student Photo + CSV manifest ]
                │
                ▼
   [ SCRFD Face Detection ]  ──fail──> [ CLAHE retry ] ──fail──> REJECT
                │ pass
                ▼
   [ MediaPipe Guardrails ]      (closed eyes, yawn, occlusion, mask)
                │
                ▼
   [ MiniFASNet Liveness ]       (spoof detection; ambiguous → manual review)
                │
                ▼
   [ ArcFace 5-point Alignment → 112×112 BGR ]
                │
                ├──> [ CodeFormer Restoration ]   (only when quality == FLAG)
                │
                ▼
   [ Tier-1 Classical ]          17 photometric/noise/geometric variants
                │
                ▼
   [ Tier-2 Pose/Geometry ]      15 variants — yaw/pitch/roll, shadow, glasses, occlusion
                │
                ▼
   [ 3DDFA_V2 Extreme Pose ]     (optional, hard yaw ≥ ±28°)
                │
                ▼
   [ Classroom Background Compositor ]   seats + occlusions
                │
                ▼
   [ Identity Validation ]       MobileFaceNet/ArcFace embedding, cosine ≥ 0.48
                │                 + CVLFace ViT-B secondary gate
                ▼
   [ Sub-Center Aggregation ]    spherical K-Means, k=3 (frontal/left/right profile)
                │
                ▼
   [ FAISS Bundle + Hub DB ]     IndexHNSWFlat + PostgreSQL face_embedding
                │
                ▼
   [ Edge Compiler ]             per-section IndexHNSWFlat / IndexHNSWSQ (8-bit)
```

### 2.2 What actually ran in this environment

Captured live from the orchestrator's own logs:

| Stage | Status | Evidence |
|---|---|---|
| SCRFD detection | ✅ Active | `FacePreprocessor initialized with scrfd_10g_bnkps.onnx (GPU=True)` |
| **MediaPipe guardrails** | ❌ **Inactive** | `Failed to initialize MediaPipe tasks API` |
| MiniFASNet liveness | ✅ Active | `MiniFASNet Anti-Spoofing Guardrail enabled.` |
| ArcFace alignment | ✅ Active | insightface `norm_crop` |
| CodeFormer restoration | ✅ Active | `FaceRestorer (CodeFormer) initialized: w=0.70, device=cuda` |
| **Tier-1 classical** | ✅ **Active** | `Tier1Augmentor initialized: 17 variants, seed=42` |
| **Tier-2 pose** | ❌ **Inactive** | `... → pose synthesis disabled` |
| 3DDFA_V2 | ⚠️ Disabled by config | `use_3ddfa: false` |
| **Background compositor** | ❌ **Inactive** | `no classroom reference photos found in assets/classroom_refs/` |
| Identity validation | ✅ Active | `IdentityValidator initialized: backend=mobilefacenet, threshold=0.48` |
| **CVLFace secondary gate** | ❌ **Inactive** | `model load failed ... → secondary validator disabled` |
| Sub-center aggregation | ✅ Active | `SubCenterEmbeddingAggregator: dim=512, k=3, IndexHNSWFlat` |
| FAISS bundle | ✅ Active | bundle written with SHA-256 checksums |

> **Headline:** of four augmentation sources, **only Tier-1 is producing variants**. Of two identity gates, **only the primary is active**. The pipeline reports success throughout.

---

## 3. Module-by-module inventory

### 3.1 `pipeline/` — core (13 files, 6,404 lines)

| File | Lines | Role | Key classes | Status |
|---|---:|---|---|---|
| `orchestrator.py` | 1,026 | Lifecycle coordinator: batching, checkpoints, DB writes, reporting | `EnrollmentOrchestrator`, `_ManualReviewQueue`, `QualityRejectionError` | ✅ Working |
| `tier2_pose.py` | 791 | Yaw/pitch/roll, shadows, glasses, occlusion via 468-pt mesh | `Tier2PoseSynthesizer`, `Tier2Config` | ❌ Inactive (MediaPipe) |
| `background_compositor.py` | 609 | Blends face onto classroom seats w/ illumination match + Gaussian falloff | `BackgroundCompositor`, `ClassroomRef`, `SeatZone` | ❌ Inactive (no refs) |
| `tier1_classical.py` | 601 | 17 photometric/noise/geometric variants, thread-pooled | `Tier1Augmentor` (22 methods) | ✅ Working |
| `preprocessor.py` | 573 | SCRFD detect, CLAHE retry, MediaPipe + MiniFASNet gates, alignment | `FacePreprocessor`, `QualityAssessment`, `PreprocessResult` | ⚠️ Partial |
| `embedding_aggregator_v2_subcenter.py` | 539 | Spherical K-Means sub-centers (k=3), HNSW bundle | `SubCenterEmbeddingAggregator` | ⚠️ Manifest bug |
| `identity_validator.py` | 523 | 512-d embeddings + cosine gate; 4 backends | `IdentityValidator`, `MobileFaceNetBackend`, `AdaFaceBackend`, `FaceNetBackend`, `MagFaceBackend` | ✅ Working |
| `tier2_3ddfa.py` | 522 | 3D Morphable Model extreme-pose re-render | `Tier2ExtremePoseSynthesizer`, `PnPPoseEstimator` | 🔲 Dormant |
| `embedding_aggregator.py` | 451 | Single-centroid aggregator + FAISS | `EmbeddingAggregator` | ⚠️ Manifest bug |
| `restoration.py` | 371 | CodeFormer / RestoreFormer++ restoration w/ similarity rollback | `FaceRestorer`, `RestoreFormerPlusPlusRestorer` | ✅ Working |
| `checkpoint_manager.py` | 232 | Crash-resume checkpointing | `CheckpointManager` | ✅ Working |
| `pipeline_profiler.py` | 164 | Per-stage latency telemetry | `PipelineProfiler`, `StageTimer` | ✅ Working |

### 3.2 `hub/` — central database (6 files, 2,586 lines)

| File | Lines | Role | Status |
|---|---:|---|---|
| `database_manager.py` | 789 | Postgres CRUD, 20 methods, session/embedding versioning | ✅ Working |
| `cvlface_validator.py` | 570 | CVLFace ViT-B secondary identity gate | ❌ Fails to load |
| `lru_subcenter_pool.py` | 543 | Slot-0 locked primary + 4 LRU dynamic slots per student | 🔲 Untested |
| `drift_healer.py` | 454 | DBSCAN outlier detection + deactivation of drifted vectors | 🔲 Untested |
| `models.py` | 228 | **SQLAlchemy 2.0 ORM** — `OrganizationNode`, `Student`, `FaceEmbedding` | ✅ Working |

### 3.3 `edge/` — edge compilation (5 files, 1,626 lines)

| File | Lines | Role | Status |
|---|---:|---|---|
| `neural_adapter.py` | 583 | Contrastive domain adaptation MLP w/ pseudo-labels | 🔲 Dormant |
| `edge_compiler.py` | 524 | Per-section FAISS bundles: `IndexHNSWFlat` / `IndexHNSWSQ` (8-bit) | ✅ Working |
| `ghostfacenet_backbone.py` | 503 | GhostFaceNetV2 edge backbone (+2% IJB-C claimed) | 🔲 Weights absent |
| `api_server.py` | 14 | Stub | ⚠️ Stub |

### 3.4 `utils/`, `monitoring/`, `config/`, root

| File | Lines | Role | Status |
|---|---:|---|---|
| `utils/quality_checks.py` | 583 | 12 quality gate functions | ✅ Working |
| `utils/audit_logger.py` | 308 | **DPDP-compliant** append-only JSONL, hashed IDs | ✅ Working |
| `utils/io_helpers.py` | 260 | CSV manifest loading + validation | ✅ Working |
| `utils/report_generator.py` | 203 | HTML enrollment report | ✅ Working |
| `monitoring/metrics.py` | 508 | Per-student/tier/batch/resource metrics | 🔲 Untested |
| `monitoring/dashboard.py` | 385 | Dashboard generation | 🔲 Untested |
| `monitoring/alerts.py` | 353 | 9 alert classes, log/email handlers | 🔲 Untested |
| `monitoring/health.py` | 327 | Health thresholds + reports | 🔲 Untested |
| `monitoring/profiler.py` | 256 | Latency buckets | 🔲 Untested |
| `monitoring/aggregator.py` | 262 | Audit log reader/aggregator | 🔲 Untested |
| `config/config_loader.py` | 348 | YAML load, validation, env overrides | ✅ Working |
| `run_vv_campaign.py` | 1,648 | V&V campaign harness | ⚠️ 11 bare excepts |
| `enroll.py` | 1,009 | CLI entry — 7 lifecycle modes | ✅ Working |
| `build_manifests.py` | 270 | XLSX → enrollment CSV | ⚠️ Absolute paths |
| `validate_photos.py` | 268 | Pre-enrollment photo QA tool | ✅ Working |

---

## 4. Findings — problems

### 🔴 E-1 — MediaPipe fails to load; two pipeline stages silently disabled

**Verified directly:**

```
protobuf   7.35.1
mediapipe  0.10.14
>>> mp.solutions.face_mesh.FaceMesh(static_image_mode=True)
AttributeError: 'google._upb._message.FieldDescriptor' object has no attribute 'label'
```

`requirements.txt:21` pins `mediapipe>=0.10.18`, but the installed version is **0.10.14** — and protobuf 7.x removed the `MessageFactory.GetPrototype` API that MediaPipe ≤0.10.14 depends on.

**Two consequences, both observed in the live run:**

1. `pipeline/tier2_pose.py` → `Failed to initialize MediaPipe tasks API ... → pose synthesis disabled`. **All 15 Tier-2 variants are lost** (yaw, pitch, roll, shadow, distance, occlusion, glasses).
2. `pipeline/preprocessor.py` → the quality guardrail is skipped (see E-2).

**Impact.** Students are enrolled from Tier-1 variants alone. Tier-1 contains **no pose variation** — it is photometric, noise and ±15° in-plane rotation only. The stated purpose of the pipeline ("head rotations up to 60 degrees") is not being met, yet enrollment reports success.

---

### 🔴 E-2 — Quality guardrail degrades to a silent no-op

`pipeline/preprocessor.py:210-224` builds the MediaPipe FaceLandmarker inside a `try/except` that logs a **warning** and leaves `self._mp_detector = None`.

`pipeline/preprocessor.py:367-373`:

```python
def _run_mediapipe_guardrail(self, img: np.ndarray) -> None:
    """Run MediaPipe strict quality checks before alignment."""
    if not self._mp_detector:
        return          # ← silently skips every check
```

**Checks bypassed:** closed eyes / blink, yawn / open mouth, heavy occlusion, face mask, extreme angle rejection.

The import guard only catches `ImportError`, but the real failure is an `AttributeError` raised at **construction** time — so `_MEDIAPIPE_AVAILABLE` stays `True` while the detector is `None`. A single warning at startup is the only signal, and the per-student path emits nothing.

**Impact.** Sleeping, masked, or heavily occluded photos enrol without objection. Because enrollment still "succeeds", nothing downstream flags the reduced assurance.

---

### 🔴 E-3 — CVLFace secondary identity gate disabled

Live log:

```
[WARNING] hub.cvlface_validator: CVLFaceValidator: model load failed
    (This modeling file requires the following packages that were not found
     in your environment: models. Run `pip install models`) → secondary validator disabled
[WARNING] pipeline.orchestrator: CVLFace secondary validator disabled (not available).
    Production enrollment requires cvlface.required: true.
```

`config/eap_config.yaml` documents this as **"P1-1: promoted to required"** but sets `required: false` with the comment *"Disable for local V&V testing to bypass HF custom code load issues."*

**Impact.** Identity preservation rests on a single embedding space (ArcFace/R50). The whole point of a secondary gate in a different space is to catch variants that drift in one space but not the other. The orchestrator correctly warns — but proceeds.

---

### 🔴 E-4 — `index_type` in the bundle manifest is hardcoded and wrong

**Verified against the built artifact:**

```
ACTUAL index class  : IndexHNSWFlat      (faiss.read_index)
MANIFEST index_type : IndexFlatIP
```

Both aggregators track the real type correctly (`self._index_type`, set at `embedding_aggregator_v2_subcenter.py:145/148`), but `save_bundle()` writes a **string literal**:

| File | Line | Code |
|---|---:|---|
| `pipeline/embedding_aggregator.py` | 373 | `"index_type": "IndexFlatIP",` |
| `pipeline/embedding_aggregator_v2_subcenter.py` | 448 | `"index_type": "IndexFlatIP",` |

**Fix:** `"index_type": self._index_type` — one word in each file.

**Impact.** Any consumer that reads the manifest to decide how to load or tune the index (e.g. setting `efSearch`, or choosing an exact-search code path) will be misled. It also invalidated my first reading of the production bundle, and would mislead any future audit.

---

### ❌ E-5 — Background compositor produces nothing

```
[WARNING] pipeline.background_compositor: no classroom reference photos found in
    assets/classroom_refs/. Place your Vignan classroom JPEGs there.
```

`assets/classroom_refs/` **does not exist**. The compositor is 609 lines implementing seat-zone placement, illumination matching, and face-radius-proportional Gaussian falloff — configured `enabled: true, max_variants: 12` — and contributes **zero variants**.

**Impact.** The augmentation set contains no true classroom-context imagery (background clutter, seat occlusion, realistic scale), which is precisely the domain gap the edge nodes face.

---

### ⚠️ E-6 — Recognizer backend name does not match the model loaded

| Setting | Value |
|---|---|
| `embedding.backend` | `"mobilefacenet"` — commented *"Edge-safe MobileFaceNet ONNX model"* |
| `models.recognizer` | `models/w600k_r50.onnx` |
| Live log | `MobileFaceNetBackend initialized: model=...w600k_r50.onnx` |

`w600k_r50.onnx` is a **ResNet-50 ArcFace model (167 MB)**. The actual MobileFaceNet weights (`w600k_mbf.onnx`, 13.6 MB) are present but unused.

**Impact.** Not a correctness bug — R50 is the stronger model — but the configuration is actively misleading. Anyone reasoning about edge parity, latency, or memory from the config name will be wrong by an order of magnitude (13.6 MB vs 167 MB). It also means enrollment embeddings come from R50 while an edge node running true MobileFaceNet would occupy a **different embedding space**, making similarity scores incomparable.

---

### ⚠️ E-7 — ~957 MB of unused model weights

| Model | Size | Referenced by |
|---|---:|---|
| `inswapper_128.onnx` | 554 MB | `download_models.py` only — **never used by the pipeline** |
| `glintr100.onnx` | 260 MB | **Nothing — completely unreferenced** |
| `1k3d68.onnx` | 143 MB | `download_models.py` only |
| `adaface_ir_18.pt` | 96 MB | `identity_validator.py` (alternate backend) |
| `w600k_mbf.onnx` | 13.6 MB | config loader default (unused at runtime) |

`inswapper_128` is a **face-swapping / identity-transfer model**. Its presence in a biometric enrollment pipeline warrants an explicit justification or removal — it has no legitimate role in augmenting a student's own face, and its download is scripted.

`models/` is **not** listed in `.gitignore`; only `models/README.md` is tracked. A `git add -A` would commit 1.6 GB.

---

### ⚠️ E-8 — Unsalted SHA-256 pseudonymisation in the audit log

`utils/audit_logger.py:58-67`:

```python
@staticmethod
def _hash_id(student_id: str) -> str:
    return hashlib.sha256(student_id.encode("utf-8")).hexdigest()
```

The module docstring correctly states *"No PII ever appears in the audit trail"* — and image bytes are hashed too, which is genuinely good practice.

**But student IDs are a tiny, highly structured space** (e.g. `221FA18101`, `231FA18001`). An attacker holding the audit log can enumerate every plausible roll number and match hashes in seconds. The pseudonymisation therefore provides **no meaningful protection** against re-identification.

**Fix:** `hmac.new(secret_key, student_id.encode(), hashlib.sha256)` with a key held outside the log, or a per-deployment salt.

---

### ⚠️ E-9 — Manifests embed absolute Windows paths

`input/sec_a_manifest.csv`:

```
photo_path
C:\Users\ggvfj\Downloads\All Projects\Smart_attendance\smartclass_enrollment_augmentation\photos\sec-a\221FA18101_VANTAKU_SUHAS.png
```

Generated by `build_manifests.py`. These manifests cannot be used inside the Docker images the project ships, on Linux, or on any other machine.

---

### ⚠️ E-10 — Weak and inconsistent database credential defaults

| Location | Credential |
|---|---|
| `docker-compose.yml:29-30` | `eap_admin` / `eap_password` (via `${VAR:-default}`) |
| `docker/init-db/01-init-db.sql:12` | `CREATE USER eap_admin WITH PASSWORD 'changeme';` |

Two different default passwords for the same account, both weak, and the SQL one is unconditional with no env override and no warning comment. Nothing fails closed if the environment variable is absent.

*Positives to weigh against this:* `.env` is untracked, `.env.example` exists with explicit "NEVER commit .env to git" guidance, and no credentials are hardcoded in Python.

---

### ⚠️ E-11 — Substantial capability implemented but dormant

| Component | Lines | Why inactive |
|---|---:|---|
| `tier2_3ddfa.py` | 522 | `use_3ddfa: false`; 3DDFA_V2 model files absent |
| `ghostfacenet_backbone.py` | 503 | Weights `ghostfacenet_v2_p22.onnx` missing |
| `neural_adapter.py` | 583 | No caller |
| `lru_subcenter_pool.py` | 543 | No caller in the enrollment path |
| `drift_healer.py` | 454 | Manual CLI only (`auto_heal: false`) |
| `monitoring/` | 2,313 | No integration into `enroll.py` |

**~4,900 lines (19% of the module)** are implemented, documented, and not reachable in a normal run.

---

### ⚠️ E-12 — Error-handling hotspots

| File | Bare `except` | `except: pass` |
|---|---:|---:|
| `run_vv_campaign.py` | 11 | 10 |
| `benchmark_pipeline.py` | 2 | 2 |
| `enroll.py` | 1 | 3 |
| `pipeline/checkpoint_manager.py` | 3 | 1 |
| `hub/cvlface_validator.py` | 2 | 1 |
| `pipeline/identity_validator.py` | 1 | 1 |

`run_vv_campaign.py` — the **V&V (verification & validation) campaign harness**, the tool whose entire purpose is to prove the system behaves correctly — swallows 21 exception paths. A V&V harness that silently absorbs failures cannot be relied on to report them.

`checkpoint_manager.py` swallowing exceptions is the more dangerous case: a failed checkpoint write that passes silently converts a resumable crash into a full re-run.

---

### 🟢 E-13 — Documentation drift (low severity)

| Claim | Reality |
|---|---|
| README: "Face Detection (SCRFD **2.5G**)" | Config uses `scrfd_10g_bnkps.onnx` (both files present) |
| `identity_validator.py:27`: "threshold of **0.35**" | Config sets `0.48`; runtime confirms `threshold=0.48` |
| Config: "MobileFaceNet ONNX model" | Loads ResNet-50 (E-6) |
| Telemetry `"models": {}` | Model provenance never recorded in output |
| `manual_review_queue.csv` | Header-only, though the 360-student run rejected 23 |

The threshold case is handled well — the docstring explicitly warns *"Do NOT cite 0.35 as 'the threshold' — always check the config"*, which is exactly the right defensive note.

---

## 5. Findings — what is genuinely well built

This module is materially stronger than the rest of the system, and the report would be misleading without saying so.

### ✅ Test coverage — the best in the repository

**178 tests pass, 1 skipped**, across 25 test files covering aggregation, weights, backends, identity validation, tiers, drift healing, DB manager, edge compilation, schema compatibility, orchestrator resiliency, robustness degradation, and bundle migration.

*By comparison, the main frontend has zero unit tests.*

### ✅ Proper ORM with real constraints

`hub/models.py` uses SQLAlchemy 2.0 declarative typing (`Mapped[]`, `DeclarativeBase`) with `UniqueConstraint`, composite `Index` definitions, `ForeignKey(ondelete="CASCADE"/"SET NULL")`, and bidirectional `relationship(back_populates=...)`.

*The main backend has no ORM at all — 313 raw `text()` call sites.* The EAP models are the better pattern in this codebase.

### ✅ Reproducibility is handled correctly

```
orchestrator.py:194   np.random.seed(self._seed)
orchestrator.py:247   Tier1Augmentor(random_seed=self._seed)
orchestrator.py:259   Tier2PoseSynthesizer(random_seed=self._seed)
aggregator:203        np.random.RandomState(self.kmeans_random_state)
```

Tier-1 documents *"Deterministic (noise/erasing use a dedicated seeded RandomState)"* — a dedicated RNG rather than relying on global state, which is the correct approach.

### ✅ Bundle integrity

Every bundle records SHA-256 checksums for both `faiss_index.bin` and `student_map.json`, plus a `schema_version` for forward compatibility (with `migrate_student_map.py` and `bundle_migration.py` supporting upgrades).

### ✅ Sound recognition architecture

- **Sub-center K-Means (k=3)** — frontal / left-profile / right-profile clusters with max-sim lookup at the edge, rather than collapsing all poses into one centroid that averages out to nobody.
- **Source-anchored weighting** (`weight_mode: source_sim`) — weights are anchored to the original aligned face, not the centroid, preventing drift reinforcement.
- **HNSW** at both hub and edge, with `IndexHNSWSQ` 8-bit scalar quantisation available at the edge for memory-constrained nodes.

### ✅ Operational maturity

- Full lifecycle CLI: `full`, `incremental`, `update_student`, `move_student`, `delete_student`, `reactivate_student`, `bulk_actions`
- Checkpoint/resume with a deliberately tuned interval (`checkpoint_every: 10`, annotated *"was 500, never fired for <100 students"*)
- Manual review queue for ambiguous spoof classifications
- Restoration rollback if identity similarity drops more than `max_similarity_drop: 0.03`
- Per-stage latency telemetry written to `telemetry_profile.json`
- HTML enrollment report per run

### ✅ Config discipline

`eap_config.yaml` annotates settings with the specific defect each addresses (`BUG-03`, `BUG-10`, `BOTTLENECK-06`, `P0-2`, `P0-3`, `P1-1`, `P1-3`, `P2-2`) and explains the mathematical rationale for sub-centers and HNSW. This is unusually good configuration hygiene.

### ✅ Real measured performance

From `output/master_faiss_bundle/telemetry_profile.json` — a genuine 360-student run:

| Stage | Count | Mean | p95 | Max | Share of runtime |
|---|---:|---:|---:|---:|---:|
| `preprocess_quality` | 360 | 20.07 ms | 23.01 ms | 982 ms | 6.9% |
| `tier1_augment` | 337 | 6.74 ms | 11.70 ms | 122 ms | 2.2% |
| `tier2_augment` | 337 | 2.41 ms | 3.91 ms | 11.5 ms | 0.8% |
| **`gpu_batch_validate`** | 90 | **338.92 ms** | 399 ms | 552 ms | **29.0%** |
| `subcenter_aggregate` | 337 | 1.31 ms | 2.01 ms | 6.64 ms | 0.4% |

**Throughput: 3.43 students/sec — 337 of 360 enrolled (93.6% acceptance) in 105 seconds.**

The single dominant cost is GPU batch embedding at 29% of wall-clock. The 982 ms `preprocess` maximum against a 23 ms p95 is first-call model warm-up, not a systemic issue.

---

## 6. Improvement recommendations

### 6.1 Correctness and integrity — do these first

| # | Recommendation | Effort | Why it matters |
|---|---|---|---|
| **I-1** | Replace the hardcoded `"index_type": "IndexFlatIP"` with `self._index_type` in both aggregators | **1 line × 2** | Bundle metadata currently misreports the index type (E-4) |
| **I-2** | Pin `mediapipe==0.10.18` **and** `protobuf<5` in `requirements.txt`, then verify `FaceMesh` constructs at import | ~1 hour | Restores Tier-2 (15 variants) and the quality guardrail (E-1) |
| **I-3** | Make degraded stages **fail loudly**: if `enable_tier2: true` but the synthesiser is unavailable, raise at startup unless an explicit `--allow-degraded` flag is passed | ~2 hours | Turns silent capability loss into a visible, deliberate decision (E-1, E-2, E-3, E-5) |
| **I-4** | Record the *effective* pipeline configuration in `bundle_manifest.json` — which stages ran, which models (name + SHA-256), which thresholds | ~3 hours | Makes every bundle self-describing and auditable; fills the empty `"models": {}` |
| **I-5** | Switch audit-log pseudonymisation to HMAC-SHA256 with a deployment secret | ~1 hour | Current unsalted hashes are trivially reversible for structured roll numbers (E-8) |
| **I-6** | Emit relative paths from `build_manifests.py`, resolved against a configurable root | ~2 hours | Makes manifests portable to Docker/Linux (E-9) |

### 6.2 Quality of the enrollment gallery

| # | Recommendation | Rationale |
|---|---|---|
| **I-7** | Populate `assets/classroom_refs/` with real Vignan classroom photographs and seat configs | The compositor (609 lines) is the only stage that introduces genuine classroom domain context — background clutter, seat occlusion, realistic scale. It currently contributes nothing (E-5). |
| **I-8** | Enable `cvlface.required: true` in production and resolve the `pip install models` dependency | A second embedding space is the only defence against variants that preserve identity in ArcFace space but not elsewhere (E-3). |
| **I-9** | Record per-variant acceptance statistics **per augmentation type** in the bundle | You currently know *how many* variants were accepted, not *which kinds* survive. This data tells you which augmentations are earning their compute. |
| **I-10** | Calibrate `identity_check_threshold` against a labelled negative set and record the FAR/FRR curve | `0.48` is annotated "FAR=10⁻⁵ calibrated" but no calibration artifact is committed. Without it the number cannot be re-derived or defended. |
| **I-11** | Add a pose-coverage assertion: reject enrollment if the accepted variant set lacks yaw diversity | Directly prevents the current failure mode — enrolling from Tier-1 only, which has no out-of-plane pose at all. |

### 6.3 Performance

| # | Recommendation | Expected gain |
|---|---|---|
| **I-12** | Increase `batch_chunk_size` from 4 and batch **all variants across students** in one GPU pass | `gpu_batch_validate` is 29% of runtime at 339 ms per 4-student batch. Larger batches amortise transfer and kernel-launch overhead — likely the single biggest win. |
| **I-13** | Warm up every ONNX session at startup with a dummy inference | Removes the 982 ms first-call spike from the first student's latency. |
| **I-14** | Convert the recognizer to FP16 or INT8 for enrollment | R50 at 167 MB dominates GPU time; FP16 typically halves it with negligible accuracy loss at this threshold. |
| **I-15** | Parallelise Tier-1 and Tier-2 generation across students with a process pool | Tier-1+Tier-2 is only 3% of runtime today, but becomes significant once E-1 is fixed and 15 more variants per student are generated. |

### 6.4 Architecture and maintainability

| # | Recommendation | Rationale |
|---|---|---|
| **I-16** | Consolidate `embedding_aggregator.py` and `embedding_aggregator_v2_subcenter.py` | 990 lines across two files with duplicated HNSW logic and the *same* manifest bug in both. Sub-centers with `k=1` reduce to the single-centroid case. |
| **I-17** | Decide the fate of the ~4,900 dormant lines (3DDFA, GhostFaceNet, neural adapter, LRU pool, monitoring) — wire them in or move them to `backup/` | Dormant-but-documented code implies capability that does not exist at runtime (E-11). |
| **I-18** | Delete `inswapper_128.onnx` and `glintr100.onnx` (814 MB) and remove inswapper from `download_models.py`, or document why a face-swap model is required | A deepfake model in a biometric enrollment pipeline needs an explicit justification (E-7). |
| **I-19** | Add `models/*.onnx`, `models/*.pth`, `models/*.pt` to `.gitignore` | Prevents an accidental 1.6 GB commit. |
| **I-20** | Replace the 21 swallowed exceptions in `run_vv_campaign.py` with explicit handling and a non-zero exit | A V&V harness that absorbs failures cannot validate anything (E-12). |
| **I-21** | Make `checkpoint_manager.py` checkpoint-write failures fatal or loudly retried | A silently failed checkpoint turns a resumable crash into a full re-run (E-12). |
| **I-22** | Align `embedding.backend` naming with the model actually loaded, and document which embedding space the edge nodes must match | Config currently says MobileFaceNet while running ResNet-50; an edge node running true MobileFaceNet would occupy an incompatible embedding space (E-6). |

### 6.5 Operations

| # | Recommendation | Rationale |
|---|---|---|
| **I-23** | Wire `monitoring/` (2,313 lines: metrics, health, alerts, dashboard) into `enroll.py` | The alerting infrastructure exists but never runs — including the low-variant alert that would have caught the Tier-2 outage. |
| **I-24** | Write rejected students to `manual_review_queue.csv` with the rejection reason | The 360-student run rejected 23 students; the queue file is header-only, so nobody can act on them (E-13). |
| **I-25** | Remove the `changeme` password from `init-db/01-init-db.sql`; require `POSTGRES_PASSWORD` with no default | Two conflicting weak defaults for the same account (E-10). |
| **I-26** | Schedule `drift_healer` (`auto_heal: true`) once embeddings accumulate | Implemented and configured, currently manual-only. |
| **I-27** | Add a CI job that runs enrollment on a 3-student fixture and asserts stage activation | Would have caught E-1, E-3 and E-5 immediately — all three are silent at runtime but obvious in a stage-activation assertion. |

---

## 7. Statistics

| Metric | Value |
|---|---:|
| Python files | 91 |
| Lines of code | 26,034 |
| Classes | 129 |
| Module-level functions | 178 |
| Tests passing | **178** (1 skipped) |
| Test files | 25 |
| Largest module | `run_vv_campaign.py` (1,648) |
| Largest pipeline module | `orchestrator.py` (1,026) |
| Dormant / unreachable code | ~4,900 lines (19%) |
| Bare `except` blocks | 35 |
| `except: pass` blocks | 34 |
| f-string SQL sites | **0** ✅ |
| Model weights on disk | 1.6 GB |
| Unused model weights | ~957 MB |
| Student photos available | 362 (5 sections) |
| Production run | 360 → 337 enrolled (93.6%) |
| Throughput | 3.43 students/sec |
| Augmentation stages active | **1 of 4** |
| Identity gates active | **1 of 2** |

### Status distribution

| Status | Count |
|---|---:|
| ✅ Working | 24 |
| ⚠️ Partial / Degraded | 9 |
| ❌ Broken / Inactive | 5 |
| 🔲 Untested / Dormant | 13 |

---

## 8. Assessment

The EAP is the most carefully engineered part of this system. It has real test coverage (178 passing tests, against zero in the frontend), a properly typed SQLAlchemy ORM with genuine constraints, correct RNG seeding for reproducibility, SHA-256 bundle checksums with schema versioning, a DPDP-conscious audit logger, and a configuration file that documents the rationale behind each tuned value. The recognition design is sound: sub-center K-Means preserves pose diversity that a single centroid would average away, source-anchored weighting avoids drift reinforcement, and HNSW with optional 8-bit quantisation is the right structure for edge deployment. The measured throughput — 337 students enrolled in 105 seconds — is entirely adequate for institutional batch sizes.

The problem is not the design. It is that **the pipeline cannot tell you when it is not doing its job**.

In the environment audited, three of four augmentation sources and one of two identity gates were inactive: MediaPipe fails to construct under protobuf 7.x, taking Tier-2 pose synthesis and the closed-eye/occlusion guardrail with it; CVLFace cannot load its dependency; and the classroom compositor has no reference images. Each failure logs a single startup warning and then proceeds, and every student thereafter enrols from Tier-1 variants alone — photometric noise and ±15° in-plane rotation, with **no out-of-plane pose variation whatsoever**. For a pipeline whose stated purpose is tolerating "head rotations up to 60 degrees", the resulting gallery does not support the recognition task it was built for. The run reports success; the bundle looks healthy; the manifest even misreports its own index type.

The fixes are mostly small and well-understood — a dependency pin, two one-word manifest corrections, a directory of classroom photographs, and a startup assertion that refuses to run degraded unless explicitly told to. The highest-value change is architectural rather than technical: **treat a disabled pipeline stage as an error, not a warning.** Every other finding in this report was detectable at startup and was allowed to pass.
