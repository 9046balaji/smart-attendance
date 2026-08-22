# 02 — The Enrollment Pipeline (End to End)

How one ID portrait becomes three FAISS sub-centers on a classroom edge node.

This document walks the complete path a student takes through the Enrollment
Augmentation Pipeline (EAP), stage by stage, naming the real functions that do
the work. Siblings: [`01-architecture.md`](01-architecture.md) for the system
shape, [`03-augmentation.md`](03-augmentation.md) for augmentation internals,
[`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md) for sub-centers
and FAISS, [`05-data-model.md`](05-data-model.md) for the schemas,
[`06-quality-and-validation.md`](06-quality-and-validation.md) for the quality
gates, [`07-edge-deployment.md`](07-edge-deployment.md) for bundle delivery,
[`08-operations.md`](08-operations.md) for runbooks,
[`09-performance.md`](09-performance.md) for timing,
[`10-security-and-compliance.md`](10-security-and-compliance.md) for DPDP and
path-traversal handling, and
[`11-testing-and-verification.md`](11-testing-and-verification.md) for the test
suite.

---

## 0. Orientation

Entry point is `enroll.py::main`. It parses CLI flags, loads
`config/eap_config.yaml`, constructs `EnrollmentOrchestrator`
(`pipeline/orchestrator.py`), calls
`orchestrator.validate_stage_activation(allow_degraded=args.allow_degraded)`,
and then dispatches on `--mode`:

| `--mode` | Orchestrator call | Output |
|---|---|---|
| `full` (default) | `enroll_batch()` | Deployable bundle in `--output` |
| `incremental` | `enroll_batch_incremental()` | **Quarantined** fragment in `<output>/partial_bundle/` |
| `update_student` | `update_student()` | Re-enrolls one student at a new `session_version` |

`enroll_batch` loads the manifest, de-duplicates `student_id` (first occurrence
wins, M-5), then iterates the student list in chunks of
`pipeline.batch_chunk_size` calling `_enroll_chunk` for each. Everything below
happens inside that loop.

### The ten stages

```mermaid
flowchart TD
  A["1. CSV ingest<br/>load_student_csv"] --> B["2. Image load<br/>safe_imread"]
  B --> C["3. Detect + align<br/>SCRFD then norm_crop 112x112"]
  C --> D["4. Quality + liveness<br/>_assess_quality, MiniFASNet"]
  D --> E["5. Tier-1 + Tier-2<br/>augment candidates"]
  E --> F["6. Batched GPU embedding<br/>get_embeddings_batch"]
  F --> G["7. Identity filter<br/>cos >= 0.48"]
  G --> H["8. Sub-center aggregation<br/>k=3 spherical k-means"]
  H --> I["9. Hub dual-write<br/>DatabaseManager.enroll_student"]
  I --> J["10. Bundle + report + audit"]
  D -.reject.-> R[("manual_review_queue.csv")]
  C -.no face.-> R
  G -.0 accepted.-> R
```

Stages 1-5 run per student on CPU; stage 6 runs once per chunk on GPU; stages
7-9 run per student again from the batched result. Stage 10 runs once per batch.

---

## 1. CSV manifest ingest and path resolution

```mermaid
flowchart TD
    ROW["CSV row"] --> REQ{"Required columns?<br/>student_id, photo_path,<br/>year, section, branch"}
    REQ -->|missing| SKIP["log warning, skip row"]
    REQ -->|ok| NORM["Normalise backslashes<br/>trim to /photos/... if present"]
    NORM --> ABS{"Absolute path?"}
    ABS -->|no| TRY["Try CWD, then /app,<br/>then CSV directory"]
    ABS -->|yes| REAL
    TRY --> REAL["os.path.realpath<br/>resolves .. and symlinks"]
    REAL --> GUARD{"Under EAP_PROJECT_ROOT<br/>or the CSV directory?"}
    GUARD -->|no| REJ["ValueError:<br/>escapes trusted roots"]
    GUARD -->|yes| OK["yield student dict"]

    style REJ fill:#f8d7da,stroke:#721c24
    style OK fill:#d4edda,stroke:#155724
```

`utils/io_helpers.py::load_student_csv(csv_path)` is a generator yielding one
dict per accepted row.

**Required columns:** `student_id`, `photo_path`, `year`, `section`, plus one of
`branch` / `department` (treated as aliases). **Optional:** `name`,
`roll_number`, `dob`, `target_path`. Missing required columns raise `ValueError`
before any row is read. The file is opened with `utf-8-sig` so a BOM from Excel
does not corrupt the first header.

Per-row validation is *skip-with-warning*, not fatal: an empty `student_id`,
empty `photo_path`, missing branch/department, empty or non-integer `year`, or
empty `section` logs a warning naming the 1-based row number and drops the row.
Those rows never reach the review queue — they were never students as far as the
pipeline is concerned. Reconciling manifest row count against `stats["total"]`
is an operator responsibility.

### Path resolution order

1. Backslashes are normalised to `/`; if the path contains `/photos/`, the
   prefix before it is trimmed so container and host manifests interoperate.
2. If not absolute: use as-is when it resolves relative to CWD, else try
   `/app/<path>` (the container layout), else resolve relative to the CSV's own
   directory.

### The path-traversal guard (SEC-01)

After resolution, the path is canonicalised with `os.path.realpath` (resolving
`..` and symlinks) and checked against two trusted roots:

- `$EAP_PROJECT_ROOT` if set, otherwise `os.path.abspath(".")`
- the CSV file's own directory (photos are commonly co-located)

A path outside both raises `ValueError` naming the row and student, aborting the
whole run — a malicious manifest cannot make the pipeline read
`../../../../etc/passwd` and hash it into the audit log. This is a *hard abort*,
not a per-row skip, and deliberately so: a manifest containing one traversal
attempt is not a manifest you want to partially trust.

> **Unverified:** the SEC-01 comment states `EAP_PROJECT_ROOT` is "set by
> `enroll.py` at startup". Grepping the tree, only `run_vv_campaign.py` sets it
> and `config/config_loader.py` reads it; `enroll.py` does not set it. In a
> normal `python enroll.py` run the project-root trusted root therefore falls
> back to the CWD. Treat the comment as stale until confirmed.

| | |
|---|---|
| **Input** | `students.csv` path |
| **Output** | Stream of dicts with `student_id, name, roll_number, branch, year, section, dob, photo_path (absolute), target_path` |
| **Fatal** | File missing, empty CSV, missing required columns, path traversal |
| **Skipped (warn)** | Empty/invalid `student_id`, `photo_path`, `branch`, `year`, `section` |
| **Also dropped** | Duplicate `student_id` (deduped in `enroll_batch`, warning logged) |

---

## 2. Image load and validation

`_enroll_chunk` first calls `compute_image_hash(photo_path)` (SHA-256 of the raw
bytes) and `audit.log_enrollment_start(student_id, image_hash)` — the hash, not
the image, is what the audit trail retains. Then
`utils/io_helpers.py::safe_imread(image_path)`:

| Check | Failure |
|---|---|
| `os.path.isfile` | `FileNotFoundError` |
| Size <= 20 MB (FR-01) | `ValueError` |
| `cv2.imread` decodes | `ValueError` (corrupt / unsupported format) |
| Dimensions >= 100x100 (FR-01) | `ValueError` |

Returns a BGR `np.ndarray`. Both the `ValueError` cases and `FileNotFoundError`
land in `_enroll_chunk`'s exception ladder (see §11) — `ValueError` counts as
`failed_detection`, `FileNotFoundError` as `failed_other`.

---

## 3. Face detection and 5-point alignment

`pipeline/preprocessor.py::FacePreprocessor.preprocess(img)`. Detection is SCRFD
via InsightFace (`models/scrfd_10g_bnkps.onnx`, prepared at
`input_size=(640, 640)`), the *same* detector family the edge nodes run —
enrollment and runtime crops must agree or every cosine measured here is
measured against a different manifold.

1. `self._detector.detect(img, max_num=1)` — largest / most-centered face.
2. **CLAHE recovery:** on zero detections the image is converted to LAB, CLAHE
   (`clipLimit=2.0`, `tileGridSize=(8, 8)`) is applied to the L channel, and
   detection is retried. If that succeeds the enhanced image replaces the
   original for the rest of the stage. Still nothing → `ValueError("No face
   detected in the source image (even after CLAHE enhancement)")`.
3. **Marginal-confidence retry mode:** confidence in
   `[CONFIDENCE_RETRY=0.65, CONFIDENCE_REJECT=0.75)` sets `_retry_mode`, which
   later forces a `PASS` quality verdict down to `FLAG` so the dual validator
   acts as the safety gate instead of the detector.
4. MediaPipe guardrail (§4) — deliberately run *after* SCRFD, because running it
   first pre-empted images that SCRFD+CLAHE could recover (C-2 fix).
5. Liveness check (§4).
6. `_assess_quality` (§4).
7. **Alignment:** `norm_crop(img, kps)` from `insightface.utils.face_align` maps
   the five landmarks (left eye, right eye, nose, left mouth, right mouth) onto
   the ArcFace canonical template by affine transform, producing a
   `(112, 112, 3)` uint8 BGR crop.
8. **Degenerate-alignment guard (BUG-07):** if `aligned_face.mean() < 5.0` or
   `> 250.0`, raise `ValueError` — a near-black or near-white crop from
   corrupted landmarks would otherwise propagate silently into the centroid.

Returns `PreprocessResult(aligned_face, bbox, landmarks, quality)`.

---

## 4. Source quality assessment and the liveness gate

### `_assess_quality` metrics and thresholds

All constants are class attributes on `FacePreprocessor`:

| Metric | How | REJECT | FLAG |
|---|---|---|---|
| Detection confidence | `bbox[4]` | `< 0.75` → `low_detection_confidence` | `< 0.85` → `low_confidence` |
| Face area ratio | bbox area / image area | `< 0.10` → `face_too_small` | `< 0.15` → `small_face` |
| Blur | Laplacian variance | — | `< 50.0` → `blurry` |
| Yaw (normalised eye-centre vs nose offset) | landmarks | `> 2.5` → `extreme_side_profile` | `> 1.5` → `extreme_pose` |
| Pitch ratio (eye-nose / nose-mouth) | landmarks | `> 2.0` → `extreme_pitch_down`; `< 0.5` → `extreme_pitch_up` | — |

`REJECT` raises `ValueError` from `preprocess`. Note the consequence for
bookkeeping: because it is a plain `ValueError` and not `QualityRejectionError`,
`_enroll_chunk` catches it in the `except ValueError` arm and files it as
`detection_failed`, not `source_quality`. That is exactly why the 23 real-world
failures in the reference run all carry the `detection_failed` prefix even
though their underlying reasons are quality verdicts
(`low_detection_confidence`, and at least one `extreme_pitch_down`).
`QualityRejectionError` exists and is handled, but nothing in the current
preprocessor raises it.

`FLAG` does not stop enrollment. It is carried into `quality_flagged` and passed
to `tier2.augment(..., quality_flagged=True)` to degrade the augmentation set,
and it is the trigger status for optional restoration
(`restoration.apply_on_status: "FLAG"`).

### MediaPipe quality guardrail

`_run_mediapipe_guardrail` (active only when `mediapipe` imports *and*
`models/face_landmarker.task` exists) rejects with `ValueError` when:

- no blendshapes are produced at all (heavy occlusion / mask / extreme angle),
- `eyeBlinkLeft > 0.65` **and** `eyeBlinkRight > 0.65` (closed eyes),
- `jawOpen > 0.80` (yawning / shouting).

### MiniFASNet anti-spoof

`_run_liveness_check` (active when `models/minifasnet_v2.onnx` exists) crops the
bbox expanded 50% each way, resizes to 80x80, scales to `[0, 1]` (BUG-01 — raw
uint8 input biased every prediction toward "real"), and runs NCHW. Classes:
`0 = printed/paper`, `1 = screen replay`, `2 = real`.

- class 0 → `ValueError`, hard reject (`detection_failed`).
- class 1 → `SpoofReviewRequiredError`, **not** a failure: the student goes to
  the manual review queue and `stats["spoof_review_queued"]` increments, because
  bright glare is routinely mistaken for a screen.

---

## 5. Augmentation (Tier-1 and Tier-2)

Summary only — see [`03-augmentation.md`](03-augmentation.md).

The candidate list starts with the aligned source itself, tagged `source_raw`
(or `source_restored` if restoration was applied and kept):

```python
all_candidates = [(source_tag, aligned_face)]
all_candidates += tier1.augment(aligned_face)                          # classical
all_candidates += tier2.augment(aligned_face, quality_flagged=...)     # pose/geometry
all_candidates += _tier2_3ddfa.augment(aligned_face)                   # if use_3ddfa
all_candidates += compositor.augment(aligned_face)                     # if enabled
```

Tier-1 (`pipeline/tier1_classical.py`) is deterministic photometric/geometric
work: brightness gamma 1.4 / 0.7, +/-15 degree rotation, Gaussian noise
sigma=10, JPEG quality 60, CLAHE clip 3.0, 3x3 blur. Tier-2
(`pipeline/tier2_pose.py`) is landmark-driven pose synthesis: yaw 20/28 degrees,
pitch 15, roll 10, illumination gradients 1.35 / 0.55, occlusion, distance
scaling, glasses overlay.

Every optional stage is wrapped in `try/except` that logs and continues —
Tier-2, 3DDFA and the compositor each degrade to "no variants from me" rather
than failing the student. **That tolerance is precisely why §14's activation
gate exists.**

---

## 6. Batched GPU embedding

```mermaid
flowchart LR
    subgraph CHUNK["One chunk = 4 students"]
        S1["student 1<br/>~46 candidates"]
        S2["student 2<br/>~46 candidates"]
        S3["student 3"]
        S4["student 4"]
    end
    S1 --> FLAT["Flatten to one list<br/>~180 face crops"]
    S2 --> FLAT
    S3 --> FLAT
    S4 --> FLAT
    FLAT --> GPU["get_embeddings_batch<br/>single ONNX call<br/>CUDAExecutionProvider"]
    GPU --> SPLIT["Split back per student<br/>by candidate offset"]
    SPLIT --> FILT["Identity filter<br/>per student"]

    style GPU fill:#e7f1ff,stroke:#0b5ed7
```

Batching exists because per-variant inference would pay kernel-launch and transfer overhead ~16,000
times for a 360-student cohort. This stage is **87.8% of wall clock** — see
[`09-performance.md`](09-performance.md).

After the per-student CPU loop, `_enroll_chunk` flattens every candidate from
every student in the chunk into one list and runs **one** forward pass:

```python
primary_embs   = self.validator.get_embeddings_batch(flat_faces)          # (N, 512) L2-normalized
secondary_embs = self.cvlface_validator.get_embeddings_batch(flat_faces)  # if available
```

Embeddings come back L2-normalized float32, so cosine similarity is a plain dot
product. Results are sliced back out per student with a running `offset`.

```mermaid
sequenceDiagram
  participant O as _enroll_chunk
  participant P as FacePreprocessor
  participant A as Tier1/Tier2
  participant V as IdentityValidator
  participant G as SubCenterAggregator
  participant D as Hub DB
  O->>P: preprocess(img) x4 students
  P-->>O: aligned 112x112 + quality
  O->>A: augment(aligned) x4
  A-->>O: ~45 candidates each
  O->>V: get_embeddings_batch(all faces)
  V-->>O: (N,512) normalized
  loop per student
    O->>O: sims = cand_embs dot source_emb
    O->>G: add_student(accepted_embs)
    O->>D: enroll_student(...)
  end
```

### Why chunking exists

`batch_chunk_size: 4`. Four students x ~45 candidates is roughly 180 crops of
112x112 in a single GPU pass. Per-image inference would pay kernel-launch and
host-to-device overhead ~45 times per student; batching the whole manifest at
once would need every candidate image resident in host RAM simultaneously.
Chunking is the compromise: batch large enough to saturate the GPU, small enough
that peak memory stays bounded on a 6 GB RTX 4050 Laptop. The chunk is the unit
of GPU work; the student remains the unit of success or failure.

---

## 7. The identity-similarity filter

```mermaid
flowchart TD
    SRC["Source embedding e_src<br/>from the ORIGINAL portrait"] --> ANCHOR
    VAR["Variant embedding e_i"] --> DOT["cos = dot product<br/>both are unit vectors"]
    ANCHOR["Anchor"] --> DOT
    DOT --> T{"cos >= 0.48?"}
    T -->|yes| CVL{"CVLFace enabled?"}
    T -->|no| REJ["reject variant"]
    CVL -->|no| ACC["accept"]
    CVL -->|yes| C2{"cvl_cos >= 0.40?"}
    C2 -->|yes| ACC
    C2 -->|no| REJ

    ACC --> POOL["accepted_embs<br/>seeded with e_src itself"]

    style ACC fill:#d4edda,stroke:#155724
    style REJ fill:#f8d7da,stroke:#721c24
```

The anchor is the **source** embedding, never a running centroid. Anchoring to a centroid would let
each accepted variant shift the target, so a chain of individually-passing variants could drift the
template away from the real face.

Per student, per candidate:

```python
sims = np.dot(cand_embs, source_embedding)
accepted_embs = [source_embedding]          # <-- source is seeded first
for i, (name, img) in enumerate(candidates):
    if float(sims[i]) >= self.validator.threshold:      # 0.48
        ...
```

**A variant is accepted iff
`cosine(variant_embedding, source_embedding) >= identity_check_threshold`, which
is `0.48`** (`pipeline.identity_check_threshold`, documented in config as
calibrated at FAR = 1e-5).

Two details that matter:

1. **`accepted_embs` begins with the source embedding itself**, before any
   variant is considered. The un-augmented aligned crop is always part of the
   identity, so an enrolled student always has at least one real, un-synthesised
   vector backing their sub-centers.
2. **Optional CVLFace second opinion.** When
   `self.cvlface_validator.is_available()`, a candidate that passes the primary
   check must *also* satisfy
   `dot(cand_cvl, source_cvl) >= cvlface_validator._threshold` (config
   `cvlface.threshold: 0.40`; the class default of 0.25 is not the deployed
   value). Failing the second check moves the candidate to `rejected`. In the
   shipped config `cvlface.required: false`, so this arm is typically inactive.

Counters `total_variants_accepted` / `total_variants_rejected` accumulate, and
`accepted` retains `(name, img, sim)` so mean similarity can be logged and
`--save-variants` can write `accepted/` and `rejected/` folders per student
(`_save_student_variants`, folder naming via `_safe_folder_name`).

### Two post-filter checks

| Condition | Effect |
|---|---|
| `num_accepted < min_valid_variants` (10) | **Alert only.** `low_variant_count` increments, the student is appended to `stats["low_variant_students"]` as `{student_id, accepted, required}`, `audit.log_low_variant_alert` fires — and enrollment continues. Sub-centers are then padded from a thin vector set, so recognition is weaker; recording who makes that visible in the bundle rather than in a log line that scrolls past. |
| `num_accepted == 0` | **Failure.** `failed_detection` increments, `no_valid_variants` is written to the review queue, `continue`. |

Reference run: **44.7 accepted variants per student, 98.6% variant accept rate,
0 low-variant alerts.**

---

## 8. Sub-center aggregation

Summary only — see
[`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md).

`self.aggregator.add_student(...)` receives `embeddings=accepted_embs` plus the
student's identity and institutional metadata. With `sub_center.enabled: true`
the aggregator is `SubCenterEmbeddingAggregator`
(`pipeline/embedding_aggregator_v2_subcenter.py`), which runs spherical k-means
with `k=3`, `max_iterations=20`, `random_state=42`, and writes 3 vectors per
student into an `IndexHNSWFlat` (`M=32`, `efConstruction=200`, `efSearch=64`,
dim 512, inner product). With sub-centers disabled it falls back to the
single-centroid `EmbeddingAggregator`.

Reference bundle: **337 students x 3 = 1011 vectors, `IndexHNSWFlat`, dim 512,
inner product.**

---

## 9. Hub dual-write

When a database URL resolves (`--db-url` → `config.database.url` →
`$DATABASE_URL`) *and* `hub.database_manager` imports, `self._db` is a
`DatabaseManager` and each enrolled student is also written to PostgreSQL:

```python
self._db.enroll_student(
    student_id=..., name=..., roll_number=...,
    metadata={"branch", "year", "section", "dob"},
    embedding=accepted_embs,
    session_version=self._session_version,
)
```

If the connection fails at construction, the orchestrator logs a warning and
runs in **flat FAISS-only mode** — this is the one dependency that degrades
without tripping the activation gate, because FAISS-only is a supported
deployment. `session_version` supports temporal identity tracking (v2 for a
six-month re-photograph, v3 the following year); old sessions stay active.

`stats["enrolled"]` increments only when `add_student` *and* the DB write both
complete without exception; an exception in either is caught, logged as
`db_or_faiss:` in the audit log, and counted as `failed_other`.

**The Hub DB is the single source of truth.** Only `compile_edge` — which reads
the Hub and therefore sees every enrolled student — may produce a deployable
edge bundle. See §13.

---

## 10. Bundle, report, and audit-log emission

Once every chunk is done, `enroll_batch` finalizes:

| Artifact | Written by | Path |
|---|---|---|
| `faiss_index.bin`, `student_map.json` (schema v2), `bundle_manifest.json` | `aggregator.save_bundle(output_dir, extra_manifest=self.build_provenance())` | `<output>/` |
| `enrollment_report.html` | `generate_enrollment_report(...)`, passed `min_valid_variants` from config so the report's "flagged" set matches what the pipeline actually alerted on | `<output>/enrollment_report.html` |
| `telemetry_profile.json` | `profiler.export_json` | `<output>/` |
| `manual_review_queue.csv` | `_ManualReviewQueue` (opened at batch start, flushed per row) | `<output>/` |
| Audit batch summary | `audit.log_batch_summary(...)` | `logs/audit_logs.jsonl` |

Then `checkpoint_mgr.clear_checkpoint()`, `tier2.close()`, `_print_summary()`.

### The provenance block

`build_provenance()` returns a `pipeline_provenance` dict that `save_bundle`
merges into `bundle_manifest.json` alongside `version: "2.0"`,
`schema_version: 2`, `student_count`, `embedding_dim`,
`sub_centers_per_student`, `total_vectors`, `index_type`, `created_at`,
`faiss_index_size_bytes`, and SHA-256 `checksums` of the index and student map.

```json
"pipeline_provenance": {
  "stages": { "tier1_classical": {"requested": true, "active": true} },
  "degraded_stages": [],
  "fully_activated": true,
  "models": { "detector": "...", "recognizer": "...", "embedding_backend": "..." },
  "thresholds": { "identity_check_threshold": 0.48, "min_valid_variants": 10 },
  "random_seed": 42,
  "low_variant_enrollments": [],
  "low_variant_count": 0
}
```

Without this, a bundle built while MediaPipe was down is shaped exactly like a
full-pipeline bundle and is indistinguishable after the fact. With it,
`jq .pipeline_provenance.fully_activated bundle_manifest.json` is the whole
triage. In a healthy run the active stages are `tier1_classical`, `tier2_pose`,
`quality_guardrail`, `liveness_minifasnet`; `background_compositor`,
`restoration`, `cvlface_secondary` and `tier2_3ddfa` are off by config and so
are neither requested nor degraded.

For partial (incremental) bundles, `build_provenance` additionally stamps
top-level `"partial": true`, `"reason"`, `"deployable": false` — top-level
deliberately, so a consumer trips over it without knowing the provenance schema.

---

## 11. Failure paths and the manual review queue

```mermaid
flowchart TD
    STU["Student"] --> P["preprocess"]
    P -->|QualityRejectionError| Q1["failed_detection++<br/>reason: source_quality"]
    P -->|SpoofReviewRequiredError| Q2["spoof_review_queued++<br/>reason: manual_review"]
    P -->|ValueError| Q3["failed_detection++<br/>reason: detection_failed"]
    P -->|Exception| Q4["failed_other++<br/>reason: unexpected_error"]
    P -->|ok| AUG["augment + filter"]
    AUG -->|"0 accepted"| Q5["failed_detection++<br/>reason: no_valid_variants"]
    AUG -->|"n accepted"| ENR["enrolled"]

    Q1 --> RQ[("manual_review_queue.csv")]
    Q2 --> RQ
    Q3 --> RQ
    Q4 --> RQ
    Q5 --> RQ
    Q1 -.-> AL[("audit log<br/>pseudonymised id")]
    Q3 -.-> AL

    style ENR fill:#d4edda,stroke:#155724
    style RQ fill:#fff3cd,stroke:#856404
```

Every non-enrolled student reaches the review queue with a real identifier. The audit log alone is
insufficient because it pseudonymises ids by design, so it cannot tell an operator *who* to
re-photograph.

`_ManualReviewQueue` writes `<output>/manual_review_queue.csv` with header
`student_id, name, roll_number, photo_path, reason, timestamp` (UTC ISO-8601),
flushing after every row so a crash does not lose the queue.

Every non-enrolled student lands here. The reason is architectural: the audit log
pseudonymises student ids for DPDP compliance, so it cannot tell an operator
*who* to re-photograph. The review queue is the operator-facing artifact; the
audit log is the compliance artifact. See
[`10-security-and-compliance.md`](10-security-and-compliance.md).

| Queue reason prefix | Raised by | Stat incremented | Typical cause |
|---|---|---|---|
| `detection_failed: ...` | any `ValueError` from `safe_imread` / `preprocess` | `failed_detection` | No face after CLAHE, quality `REJECT` (`low_detection_confidence`, `face_too_small`, `extreme_side_profile`, `extreme_pitch_down/up`), MediaPipe guardrail, printed spoof, degenerate alignment |
| `source_quality: ...` | `QualityRejectionError` | `failed_detection` + `source_quality_reject` | Reserved subclass; not currently raised by the preprocessor |
| *(spoof message)* | `SpoofReviewRequiredError` | `spoof_review_queued` | MiniFASNet class 1 (screen/glare) — ambiguous, needs a human |
| `no_valid_variants: ...` | post-filter check, `num_accepted == 0` | `failed_detection` | Every variant scored below 0.48 |
| `unexpected_error: <Type>: ...` | catch-all `except Exception` | `failed_other` | Anything else; the audit log records only the exception *type*, not the message |

The `db_or_faiss:` failure in stages 8-9 is the one path that increments
`failed_other` **without** a review-queue row — the photo was fine, the
infrastructure was not.

```mermaid
stateDiagram-v2
  [*] --> Ingested
  Ingested --> Loaded: safe_imread ok
  Ingested --> Failed: file/size/decode error
  Loaded --> Aligned: face detected
  Loaded --> Failed: no face / quality REJECT
  Loaded --> Review: spoof class 1
  Aligned --> Filtered: variants embedded
  Filtered --> Failed: 0 accepted
  Filtered --> Enrolled: at least 1 accepted
  Enrolled --> Enrolled: low_variant alert only
  Failed --> Review: queue row written
  Enrolled --> [*]
  Review --> [*]
```

Reference run: **360 students in manifest → 337 enrolled, 23 failed detection,
0 other failures, 0 low-variant alerts, 6m10s on an RTX 4050 Laptop (6 GB).**
All 23 failures are `detection_failed`, dominated by `low_detection_confidence`
with at least one `extreme_pitch_down`, and all 23 appear in
`manual_review_queue.csv` with student id, name, roll number, photo path, reason
and timestamp — enough for an operator to go re-photograph exactly those
students.

---

## 12. Checkpoint and resume

`pipeline/checkpoint_manager.py::CheckpointManager`, constructed with
`checkpoint_every = pipeline.checkpoint_every` (**10**).

After each chunk, `should_checkpoint(self.stats["total"])` returns true when the
running total is a positive multiple of 10, and `save_checkpoint` writes into
`<output>/checkpoints/`:

| File | Contents |
|---|---|
| `checkpoint_index.bin` | Partial FAISS index |
| `checkpoint_student_map.json` | Partial student map |
| `checkpoint.json` | `last_student_index`, `stats`, `students_in_index` |

All three are written to a temp file in the same directory and `os.replace`d
into position (Q-4), and **the metadata is written last** — its presence is the
signal that the other two are complete. Checkpoints are only ever taken between
students, never mid-student.

`--resume` calls `load_checkpoint()`, which returns `None` (start fresh, warn)
rather than raising when metadata is missing, either data file is missing, JSON
is unreadable, or `faiss_index.ntotal != meta["students_in_index"]`. On success
the orchestrator restores `aggregator.index`, `aggregator.student_map`,
`aggregator._current_idx` and `stats`, backfills stat keys added since the
checkpoint was written (MI-7), sets `stats["skipped_checkpoint"] = start_idx`,
and begins the chunk loop at `last_student_index + 1`.

`clear_checkpoint()` runs on success so a stale checkpoint cannot contaminate the
next run. The config comment records why the value is 10 and not the original
500 (BOTTLENECK-06): at 500 the checkpoint never fired for a sub-100-student
batch, so a crash at student 69 restarted from zero. Raise it to 100-500 for
institutional batches of 1000+.

---

## 13. Incremental mode and the partial-bundle invariant

`enroll_batch_incremental` asks the Hub for `get_enrolled_student_ids()`
(falling back to the in-memory `student_map` keys), filters those students out of
the manifest, writes the remainder to a temporary CSV, and delegates to
`enroll_batch` — so every stage above applies unchanged.

The safety problem: a fresh process starts with an empty aggregator, and nothing
seeds it from the Hub. **Whatever it writes contains only the newly-added
students.** Deploying that fragment to an edge node erases recognition for the
entire existing cohort.

The invariant is enforced three ways rather than documented once:

1. Output is quarantined in `<output>/partial_bundle/` — never the directory the
   operator passed to `--output` and will deploy from.
2. `_write_partial_marker` drops `INCOMPLETE_DO_NOT_DEPLOY.txt` there, naming
   the student count and the fix — for the human who runs `ls` before `scp`.
3. `build_provenance` stamps top-level `"partial": true` /
   `"deployable": false` into `bundle_manifest.json` — for tooling.

The empty case (`filtered_students` is empty, everything already enrolled) still
flushes and marks the directory: an empty fragment is the most dangerous one to
deploy. `enroll.py` additionally prints a loud reminder after an incremental run
without `--compile-edge`.

The deployable bundle always comes from
`compile_edge.py --target <YEAR/BRANCH/SECTION>` (or `enroll.py --compile-edge`),
which reads the Hub and therefore sees every student. See
[`07-edge-deployment.md`](07-edge-deployment.md).

`update_student` is the single-student variant: it re-runs `_enroll_chunk` at a
new `session_version` and logs a BUG-02 reminder that HNSW has no in-place
delete, so stale vectors persist on edge nodes until the section is recompiled.

---

## 14. The stage-activation gate

### The failure it prevents

MediaPipe's `FaceLandmarker` failed to load inside the Docker image because
`libGLESv2.so.2` was missing from the base layer. Both call sites catch the
exception and log a warning:

- `FacePreprocessor.__init__` → `self._mp_detector = None` → **the quality
  guardrail silently stops running**
- `Tier2PoseSynthesizer` → no landmarker → **Tier-2 pose synthesis silently
  produces nothing**

Enrollment continued. Every student "enrolled". The run reported success and the
bundle looked structurally identical to a healthy one. The only visible symptom
was variants per student sitting at roughly 21 instead of 44.7 — a number nobody
had a baseline for at the time. Adding `libgles2` to the image restored both
stages and the count rose to 44.7.

That is a full-cohort quality regression that shipped clean. The gate exists so
it cannot happen twice.

### How it works

`_describe_stage_activation()` builds, at construction time, a
`{stage: {"requested": bool, "active": bool}}` map by probing the *actual live
objects*, not the config:

| Stage | `requested` | `active` probe |
|---|---|---|
| `tier1_classical` | always | `self.tier1 is not None` |
| `tier2_pose` | `pipeline.enable_tier2` | `tier2._face_landmarker` or `tier2._face_mesh` |
| `tier2_3ddfa` | `tier2.use_3ddfa` | `self._tier2_3ddfa is not None` |
| `quality_guardrail` | always | `preprocessor._mp_detector` |
| `liveness_minifasnet` | always | `preprocessor._liveness_session` |
| `background_compositor` | `compositor.enabled` | compositor exists and `is_available()` |
| `cvlface_secondary` | `cvlface.required` | `cvlface_validator.is_available()` |
| `restoration` | `restoration.enabled` | `self.restorer is not None` |

`degraded_stages()` returns the sorted names where `requested and not active`.
`validate_stage_activation(allow_degraded=False)` raises `RuntimeError` naming
them, with three explicit remedies: fix the stage, disable it in config, or pass
`--allow-degraded`. With `--allow-degraded` it logs at ERROR and proceeds,
noting that bundles built now are not comparable to full-pipeline bundles — and
the degradation is still stamped into the manifest either way.

`enroll.py` calls it immediately after constructing the orchestrator and before
any student is touched, so a misconfigured image fails in seconds rather than
after a six-minute run.

Note the asymmetry that makes this workable: a stage turned **off in config** is
not requested and therefore never degraded. Only the gap between *asked for* and
*came up* is fatal. `cvlface.required: false` and `restoration.enabled: false`
in the shipped config are deliberate choices, and the gate stays quiet about
them.

---

## 15. Configuration quick reference

| Key | Value | Effect |
|---|---|---|
| `pipeline.identity_check_threshold` | `0.48` | Variant accept floor (cosine) |
| `pipeline.min_valid_variants` | `10` | Alert threshold; **does not block enrollment** |
| `pipeline.checkpoint_every` | `10` | Students between checkpoints |
| `pipeline.batch_chunk_size` | `4` | Students per GPU batch pass |
| `pipeline.random_seed` | `42` | Seeds numpy globally and both augmentors |
| `pipeline.enable_tier2` | `true` | Tier-2 pose synthesis |
| `sub_center.k` | `3` | Vectors written per student |
| `hnsw.enabled` / `M` / `efConstruction` / `efSearch` | `true` / `32` / `200` / `64` | `IndexHNSWFlat` build and query |
| `cvlface.required` / `threshold` | `false` / `0.40` | Secondary validator (off by default) |
| `restoration.enabled` | `false` | CodeFormer restoration (dependency unavailable) |
| `compositor.enabled` | `false` | Needs operator-supplied classroom photos |
| `tier2.use_3ddfa` | `false` | 3DMM hard-yaw re-render |

Determinism note: `random_seed` seeds the global numpy RNG *and* is passed to
`Tier1Augmentor` and `Tier2PoseSynthesizer`, and is recorded in the provenance
block. Reproducibility across runs is claimed by design; whether it holds
bit-for-bit under GPU non-determinism is **not verified here** — see
[`11-testing-and-verification.md`](11-testing-and-verification.md).

---

## 16. What is not measured here

Every number in this document comes from `config/eap_config.yaml`, the source
files named above, or the verified reference run (360 → 337, 44.7 variants,
98.6% accept, 6m10s, 1011 vectors). No per-stage latency breakdown, no
recognition-accuracy figure and no throughput scaling curve is asserted here.
The pipeline emits `telemetry_profile.json` via `PipelineProfiler` with
per-stage timings (`preprocess_quality`, `tier1_augment`, `tier2_augment`,
`gpu_batch_validate`, `subcenter_aggregate`, `hub_db_write`), and
[`09-performance.md`](09-performance.md) is the place for those numbers.
