# 06 — Quality Gates, Liveness and Identity Validation

This document is the reference for every gate that sits between a student's ID
portrait and their vector in the FAISS index. It covers what each gate
measures, how it computes it, the thresholds and config keys that drive it, the
verdict vocabulary it emits, and what happens to a student who fails it.

Siblings: [`02-enrollment-pipeline.md`](02-enrollment-pipeline.md) (stage order
and orchestration), [`03-augmentation.md`](03-augmentation.md) (what the
identity filter is filtering), [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md)
(what happens to accepted variants), [`09-performance.md`](09-performance.md)
(cost of each gate and the small-face regime),
[`10-security-and-compliance.md`](10-security-and-compliance.md)
(anti-spoofing and the pseudonymised audit trail),
[`11-testing-and-verification.md`](11-testing-and-verification.md) (the runs
that produced the numbers quoted here).

Source of truth for every number below: `utils/quality_checks.py`,
`validate_photos.py`, `pipeline/preprocessor.py`, `pipeline/identity_validator.py`,
`pipeline/restoration.py`, `hub/cvlface_validator.py`, `pipeline/orchestrator.py`,
`config/eap_config.yaml`.

---

## 1. Verdict vocabulary

| Verdict | Meaning | Effect |
|---|---|---|
| `PASS` | Gate found nothing wrong | Continue |
| `FLAG` | Usable but degraded; the issue text is recorded | Continue. In the preprocessor a FLAG is also the trigger condition for restoration (`restoration.apply_on_status: "FLAG"`) and the state the low-confidence retry path forces so the identity validators act as the safety gate |
| `REVIEW` | Ambiguous — a human must decide | Student written to `manual_review_queue.csv`; not enrolled automatically |
| `REJECT` | Photo cannot yield a trustworthy embedding | Student not enrolled; row added to `manual_review_queue.csv` with the reason |
| `SKIPPED` | The gate itself failed to run | Fail-safe: the gate abstains and the preprocessor's verdict stands (see §4.6) |

`QualityAssessment.status` in `pipeline/preprocessor.py` only ever carries
`PASS` / `FLAG` / `REJECT`. `REVIEW` and `SKIPPED` are introduced by
`validate_photos.py` and by `SpoofReviewRequiredError` routing in the
orchestrator.

---

## 2. The gate cascade

```mermaid
flowchart TD
    A[Source photo] --> B[SCRFD detect<br/>input_size 640x640, max_num 1]
    B -->|no face| C[CLAHE retry<br/>clipLimit 2.0, tile 8x8]
    C -->|still no face| R1[REJECT: no face detected<br/>even after CLAHE]
    C -->|face found| D
    B -->|face found| D[MediaPipe guardrail<br/>face_landmarker.task blendshapes]
    D -->|no blendshapes / blink / jawOpen| R2[REJECT: MediaPipe Guardrail]
    D --> E[MiniFASNet liveness<br/>minifasnet_v2.onnx, 80x80]
    E -->|class 0 printed / paper| R3[REJECT: printed-paper spoof]
    E -->|class 1 screen / glare| Q1[REVIEW: SpoofReviewRequiredError]
    E -->|class 2 real| F[_assess_quality<br/>confidence, face_ratio, blur, yaw, pitch]
    F -->|REJECT| R4[REJECT: low_detection_confidence /<br/>face_too_small / extreme_side_profile /<br/>extreme_pitch_down / extreme_pitch_up]
    F -->|PASS or FLAG| G[norm_crop affine<br/>to 112x112 ArcFace canonical]
    G --> H{degenerate crop guard<br/>mean pixel below 5.0 or above 250.0}
    H -->|degenerate| R5[REJECT: degenerate 112x112 crop]
    H -->|ok| I[source embedding<br/>512-d, L2-normalised]
    I --> J[Tier-1 / Tier-2 / 3DDFA / compositor variants]
    J --> K{cosine variant vs source<br/>at least 0.48}
    K -->|below| X[variant discarded]
    K -->|at or above| L{CVLFace secondary<br/>at least 0.40 - currently disabled}
    L -->|below| X
    L -->|pass or unavailable| M[variant accepted]
    M --> N{accepted count above zero}
    N -->|zero| R6[REJECT: no_valid_variants]
    N -->|above zero| O[aggregate to K sub-centres, FAISS<br/>ENROLLED]
    R1 --> Q2[manual_review_queue.csv]
    R2 --> Q2
    R3 --> Q2
    R4 --> Q2
    R5 --> Q2
    R6 --> Q2
    Q1 --> Q2
```

The source-image gates in `utils/quality_checks.py` run in the pre-flight tool
`validate_photos.py`, which grades a cohort *before* the full enrollment run;
see §4.

**No non-enrolled student disappears.** Every failure branch in
`pipeline/orchestrator.py` — `QualityRejectionError`, `SpoofReviewRequiredError`,
the generic `ValueError` from detection, unexpected exceptions, and
`no_valid_variants` — calls `review_queue.add(student, reason)`. The audit log
pseudonymises student IDs for DPDP compliance and therefore cannot tell an
operator *who* to re-photograph; `manual_review_queue.csv` is the
operator-facing artifact.

---

## 3. Detection and alignment

### 3.1 Detector

`FacePreprocessor` loads `models/scrfd_10g_bnkps.onnx` through
`insightface.model_zoo.get_model` and calls
`prepare(ctx_id, input_size=(640, 640))`. The explicit `input_size` is
required: without it SCRFD's `detect()` asserts on `input_size` being `None`.
`detect(img, max_num=1)` returns the largest / most-centred face as
`[x1, y1, x2, y2, score]` plus 5-point landmarks
`[left_eye, right_eye, nose, left_mouth, right_mouth]`.

If detection returns nothing, the image is converted to LAB, CLAHE
(`clipLimit=2.0`, `tileGridSize=(8,8)`) is applied to the L channel, and
detection is retried on the enhanced image (which then becomes the working
image if it succeeds). Only if that also fails is
`ValueError("No face detected in the source image (even after CLAHE enhancement)")`
raised.

`detector.mode` in `config/eap_config.yaml` is `"scrfd"`.
`"retinaface_enrollment"` is a reserved hook: any other mode logs a warning and
falls back to SCRFD.

### 3.2 Face-level quality assessment (`_assess_quality`)

Class constants on `FacePreprocessor` — these are code constants, not config
keys:

| Constant | Value | Metric |
|---|---|---|
| `CONFIDENCE_REJECT` | 0.75 | SCRFD detection score |
| `CONFIDENCE_RETRY` | 0.65 | relaxed retry band floor |
| `CONFIDENCE_FLAG` | 0.85 | flag band |
| `FACE_RATIO_REJECT` | 0.10 | bbox area / frame area |
| `FACE_RATIO_FLAG` | 0.15 | — |
| `BLUR_SCORE_FLAG` | 50.0 | Laplacian variance |
| `BLUR_SCORE_PASS` | 100.0 | — |
| `YAW_FLAG` | 1.5 | normalised eye-centre-to-nose offset |
| `YAW_REJECT` | 2.5 | — |
| `PITCH_DOWN_REJECT` | 2.0 | eye-to-nose / nose-to-mouth vertical ratio |
| `PITCH_UP_REJECT` | 0.5 | — |

Yaw is `abs(eye_center_x - nose_x) / max(face_width * 0.3, 1.0)`; pitch is
`dist_eye_nose / max(dist_nose_mouth, 1e-5)`. Both are landmark ratios, not
calibrated degrees.

Rejection reasons, in evaluation order: `low_detection_confidence`,
`face_too_small`, `extreme_side_profile`, `extreme_pitch_down`,
`extreme_pitch_up`. FLAG reasons are comma-joined from `low_confidence`,
`small_face`, `blurry`, `extreme_pose`.

**Retry band.** A detection whose confidence falls in `[0.65, 0.75)` sets
`_retry_mode`; if the assessment would otherwise be `PASS` it is forced to
`FLAG` with `,low_conf_retry` appended, so the identity validators — not the
detector score alone — decide the student's fate.

### 3.3 Alignment and the degenerate-crop guard

`norm_crop(img, kps)` from `insightface.utils.face_align` computes the affine
transform mapping the 5 landmarks onto the standard ArcFace template, producing
a `(112, 112, 3)` uint8 BGR crop.

Geometrically invalid landmarks (extreme pose, corrupted `kps`) can make
`norm_crop` return a near-black or near-white frame that would otherwise
propagate silently through augmentation and poison the student's centroid. The
guard (BUG-07 fix) rejects it:

```python
face_mean = float(aligned_face.mean())
if face_mean < 5.0 or face_mean > 250.0:
    raise ValueError(
        f"Alignment produced a degenerate 112x112 crop (mean pixel={face_mean:.1f}). "
        "This usually indicates extreme pose or corrupted landmarks."
    )
```

### 3.4 Observed detection rejections

On the verified 360-student cohort: **337 enrolled, 23 rejected at detection,
0 other failures.** All 23 appear in `manual_review_queue.csv` with an
actionable reason. The dominant reason is `low_detection_confidence`; at least
one student was rejected as `extreme_pitch_down (confidence=0.77)` — note that
confidence there is *above* `CONFIDENCE_REJECT`, so it was the pitch ratio, not
the detector score, that failed.

---

## 4. Source-image quality gates (`utils/quality_checks.py`)

These grade the **raw capture**, which the preprocessor never sees again once
it has cropped to the detected face. `validate_photos.py` runs `check_lighting`
and `check_resolution` alongside `preprocessor.preprocess()` and combines the
verdicts. `run_all_quality_checks()` additionally exposes blur, occlusion and
pose for standalone use.

### 4.1 Blur — variance of Laplacian

`cv2.Laplacian(gray, cv2.CV_64F).var()`. The Laplacian is the discrete second
derivative (kernel `[[0,1,0],[1,-4,1],[0,1,0]]`); its variance across the frame
is high where sharp edges exist and collapses toward zero for smooth,
defocused images.

- `< 50` → `REJECT` ("Image is very blurry.")
- `< 100` → `FLAG` ("Image is somewhat blurry.")
- otherwise `PASS`

The preprocessor computes the same metric on the source frame and uses `50.0`
as `BLUR_SCORE_FLAG`.

### 4.2 Lighting and exposure

On the greyscale frame: `avg_brightness = gray.mean()`,
`std_brightness = gray.std()`, plus a 256-bin histogram giving
`dark_pixels = hist[:50].sum() / gray.size` and
`bright_pixels = hist[200:].sum() / gray.size`.

| Condition | Issue token |
|---|---|
| `avg < 50` | `TOO_DARK: Average brightness is very low.` |
| `avg < 80` | `SLIGHTLY_DARK: Image could use more light.` |
| `avg > 220` | `OVEREXPOSED: Image is too bright/washed out.` |
| `avg > 200` | `SLIGHTLY_BRIGHT: Image is a bit bright.` |
| `std < 25` | `LOW_CONTRAST: Image has very low contrast.` |
| `dark_pixels > 0.4` | `SHADOWS: Large dark areas detected.` |
| `bright_pixels > 0.4` | `HIGHLIGHTS: Large overexposed areas.` |

Status is `REJECT` if any issue is `TOO_DARK` or `OVEREXPOSED`, else `FLAG` if
any issue at all, else `PASS`. On the real cohort this gate flags genuine
overexposure (`HIGHLIGHTS: Large overexposed areas`) rather than firing
indiscriminately.

### 4.3 Occlusion — MediaPipe FaceMesh Eye Aspect Ratio

468-point FaceMesh (`static_image_mode=True`, `max_num_faces=1`,
`refine_landmarks=True`, `min_detection_confidence=0.5`). EAR per eye from six
landmarks (`_LEFT_EYE_LANDMARKS = [33, 160, 158, 133, 153, 144]`,
`_RIGHT_EYE_LANDMARKS = [362, 385, 387, 263, 373, 380]`):

```
EAR = (||p2 - p6|| + ||p3 - p5||) / (2 * ||p1 - p4||)
```

- `avg_ear < 0.20` → `REJECT` (eyes closed)
- `avg_ear < 0.25` → issue recorded (possible blink or squint) → `FLAG`
- `min(L, R) / max(L, R) < 0.5` → eye-asymmetry issue (wink, or one eye occluded)
- lip vertical spread `< 0.005` of frame height → possible mask or hand over mouth
- face-ROI greyscale `std < 20` → possible uniform occlusion

If MediaPipe finds no mesh at all the gate returns `PASS` and leaves detection
to InsightFace. A legacy Haar-cascade fallback
(`_check_occlusion_haar_fallback`) exists only for environments without
MediaPipe and is explicitly deprecated (high false-negative rate with glasses
and non-frontal poses).

### 4.4 Pose — solvePnP on six landmarks

Nose tip (1), chin (152), eye outer corners (33, 263) and mouth corners
(61, 291) are matched against a generic 3D face model with an approximate
camera matrix (`focal_length = w`, principal point at frame centre, zero
distortion) and solved with `cv2.SOLVEPNP_ITERATIVE`, then converted through
`cv2.Rodrigues` and `cv2.decomposeProjectionMatrix` to Euler angles.

- `|yaw| > 25°` (turned) / `> 15°` (slight turn)
- `|pitch| > 20°` (tilted up or down)
- `|roll| > 15°` / `> 10°` (tilted sideways)
- Severity: `REJECT` if `|yaw| > 35` or `|pitch| > 30` or `|roll| > 25`, else `FLAG`
- solvePnP failure → `FLAG` ("Could not estimate head pose from landmarks.")

A Haar fallback (`_check_pose_haar_fallback`) exists and is likewise
deprecated.

### 4.5 The face-aware resolution gate

This is the gate that changed, and the reason matters.

**The old rule.** Resolution was judged on the whole frame: assume the face
occupies 15% of the image (`_ASSUMED_FACE_FRAME_FRACTION = 0.15`) and require
at least 300,000 pixels of frame. Applied to a real cohort of cropped 476×476
ID portraits — 0.227 MP, but with the face filling nearly the entire frame — it
rejected **100% of them**. It also failed in the opposite direction: a
4000×3000 photograph containing a tiny face sailed past a 12 MP frame check
while carrying almost no usable face detail.

**The current rule.** `check_resolution(img, face_ratio=...)` takes the
*measured* face ratio from the detector (`QualityAssessment.face_ratio`, passed
in by `validate_photos.py` after preprocessing) and asks the only question that
determines embedding quality: does the face region meet the recognizer's input
size, `_EMBEDDING_INPUT_SIDE = 112`?

```python
ratio     = face_ratio if face_ratio and face_ratio > 0 else _ASSUMED_FACE_FRAME_FRACTION
face_side = int((total_pixels * ratio) ** 0.5)
measured  = face_ratio is not None and face_ratio > 0
```

- `w < 112 or h < 112` → `REJECT` (frame smaller than the recognizer input)
- `face_side < 112` → `REJECT` (the crop would have to be upscaled)
- `112 <= face_side < 168` (`112 * 1.5`) while still `PASS` → `FLAG` (little margin)
- **advisory only:** `not measured and total_pixels < 300_000 and status == "PASS"`
  → `FLAG`. Once a face has actually been measured and comfortably exceeds
  112 px, frame megapixels say nothing further about embedding quality, so the
  whole-frame rule is demoted and no longer fires — flagging on it would mark
  every tightly cropped portrait without discriminating good from bad.

When `face_ratio` is absent, the issue text is prefixed `Estimated ` so an
operator can tell a measurement from an assumption.

```mermaid
flowchart TD
    A[check_resolution img, face_ratio] --> B{w or h below 112}
    B -->|yes| R1[REJECT<br/>frame below recognizer input]
    B -->|no| C{face_ratio measured?}
    C -->|no| D[ratio = 0.15 assumed<br/>issues prefixed 'Estimated']
    C -->|yes| E[ratio = measured face_ratio]
    D --> F[face_side = sqrt of total_pixels times ratio]
    E --> F
    F --> G{face_side below 112}
    G -->|yes| R2[REJECT<br/>face below 112x112 recognizer input]
    G -->|no| H{face_side below 168}
    H -->|yes| R3[FLAG<br/>little margin above 112 px]
    H -->|no| I{face measured?}
    I -->|no, and frame under 300k px| R4[FLAG advisory<br/>low frame resolution, face unmeasured]
    I -->|yes| R5[PASS<br/>whole-frame rule is advisory only]
```

**Verified behaviour of the current gate**

| Input | Verdict | Why |
|---|---|---|
| Real 476×476 ID portrait | `PASS` | measured face comfortably exceeds 112 px |
| 300×300, face ≈ 140 px | `FLAG` | above 112 but below the 168 px margin |
| 200×200, face ≈ 93 px | `REJECT` | face below the 112×112 recognizer input |
| 4000×3000 with a tiny face | `REJECT` | the case the old whole-frame rule missed entirely |
| Darkened frame | `REJECT` | via the lighting gate (`TOO_DARK`) |
| Blown-out frame | `REJECT` | via the lighting gate (`OVEREXPOSED`) |

On the real cohort the resolution gate passes all photos.

### 4.6 Severity ordering and the fail-safe

`validate_photos.py` defines the combination rule:

```python
_STATUS_SEVERITY = {"": 0, "PASS": 1, "FLAG": 2, "REVIEW": 3, "REJECT": 4}
```

`_worst_status(*statuses)` returns the most severe verdict present, defaulting
to `PASS` when nothing was set. The final row status is
`_worst_status(preprocessor_status, resolution_status, lighting_status)`: a
photo can produce a confidently detected face and still be too small or too
dark to yield a usable embedding, so the worst verdict across both stages wins,
and when the result is not `PASS` the source issue text is appended to the
reason.

**Fail-safe.** The source-gate block sits in its own `try/except`. If a gate
raises, `resolution_status` and `lighting_status` are recorded as `SKIPPED`,
`source gate unavailable: {err}` is appended to the issues, and the
preprocessor's verdict stands unchanged. `SKIPPED` is not in the severity map,
so `_STATUS_SEVERITY.get` returns 0 and it can never escalate anything. The
reasoning is deliberate: **a broken gate is an infrastructure fault, not
evidence of a bad photo**, and must never convert a usable capture into a
rejection.

---

## 5. Liveness and anti-spoofing — MiniFASNet

```mermaid
flowchart TD
    FACE["Aligned face crop"] --> MF["MiniFASNet v2<br/>3-class softmax"]
    MF --> CLS{"argmax class"}
    CLS -->|"0 - spoof/print"| HARD["Hard reject<br/>ValueError"]
    CLS -->|"1 - screen/glare"| AMB["SpoofReviewRequiredError"]
    CLS -->|"2 - live"| PASS["Continue to augmentation"]
    AMB --> RQ[("manual_review_queue.csv<br/>operator decides")]

    style PASS fill:#d4edda,stroke:#155724
    style HARD fill:#f8d7da,stroke:#721c24
    style AMB fill:#fff3cd,stroke:#856404
```

The ambiguous class routes to **manual review rather than rejection**. A screen-glare signal on a
genuine photograph is common enough that auto-rejecting it would silently drop real students; an
operator can resolve it in seconds.

Loaded from `models/minifasnet_v2.onnx` when that file exists; absent model
means the check is a no-op (`self._liveness_session is None` → return).

Input preparation: the detection bbox is expanded by 50% on each side
(MiniFASNet needs face-plus-background context), clipped to the frame, resized
to 80×80, then **divided by 255** into `[0.0, 1.0]` before NCHW transposition.
That normalisation is the BUG-01 audit fix — feeding raw uint8 made the logits
dominated by large magnitudes and biased every prediction toward the
high-intensity class.

Classes, taken as `argmax` over the output logits:

| Class | Meaning | Outcome |
|---|---|---|
| 0 | printed / paper spoof | hard `REJECT` — `ValueError("Anti-Spoofing Guardrail: Face detected as printed/paper spoof (class 0)")` |
| 1 | screen replay / glare | `SpoofReviewRequiredError` → manual review queue |
| 2 | real face | pass |

**Why class 1 is routed rather than rejected.** `SpoofReviewRequiredError`
subclasses `ValueError` specifically so the orchestrator can catch it *before*
the generic detection-failure handler and write the student to
`manual_review_queue.csv` (counter `spoof_review_queued`) instead of a failure
bucket. The screen/glare class is genuinely ambiguous: a bright window or a
glossy laminated ID card produces much the same specular signature as a replay
attack. A hard reject on an ambiguous signal would silently exclude legitimate
students from attendance, while routing to review preserves the security
posture — nothing auto-enrols — and keeps the outcome actionable by a human.
Class 0, printed paper, has no benign explanation for an ID-portrait
enrollment and is rejected outright.

Non-`ValueError` internal failures of the liveness session are logged as a
warning and swallowed — the same fail-safe principle as §4.6.

---

## 6. MediaPipe quality guardrail

Enabled when `mediapipe` is importable *and* `models/face_landmarker.task`
exists, via `vision.FaceLandmarker` configured with
`output_face_blendshapes=True`, `output_facial_transformation_matrixes=True`,
`num_faces=1`.

Ordering matters and is a deliberate fix (C-2): the guardrail runs **after**
SCRFD detection succeeds, not before. Running it on the raw image caused
premature rejection of images that SCRFD plus CLAHE could recover.

Checks, all raising plain `ValueError` (so the orchestrator's
`detection_failed:` branch queues the student for review):

- **No blendshapes returned** → `REJECT`. SCRFD found a face but the strict 3D
  landmarker cannot model it, which strongly implies heavy occlusion (a mask)
  or an extreme angle.
- **`eyeBlinkLeft > 0.65` AND `eyeBlinkRight > 0.65`** → `REJECT` (eyes closed).
  Both eyes must exceed the threshold, so a wink or a single-eye artefact does
  not reject.
- **`jawOpen > 0.80`** → `REJECT` (mouth unnaturally wide open — yawning,
  shouting).

---

## 7. Identity validation — the core filter

### 7.1 The rule

Every candidate — the source crop itself plus every Tier-1, Tier-2, 3DDFA and
compositor variant — is embedded by `IdentityValidator` (512-d, L2-normalised)
and accepted iff

```
cosine(variant_embedding, source_embedding) >= identity_check_threshold
```

with `pipeline.identity_check_threshold: 0.48` in `config/eap_config.yaml`
(FAR = 10⁻⁵ calibrated). Because both vectors are L2-normalised the cosine is a
plain dot product, and the orchestrator scores an entire chunk in one batched
GPU forward pass (`get_embeddings_batch`, then
`np.dot(cand_embs, source_embedding)`).

`IdentityValidator.__init__` carries a class default of `0.35` and its
docstring says outright that this is not the deployed value. Always read
`pipeline.identity_check_threshold`.

`compute_adaptive_threshold(quality_score, sharpness_var)` also exists on the
validator: a sigmoid on landmark sharpness scales the threshold by
`0.85 + 0.15 * sigmoid(0.05 * (sharpness_var - 50))`, clipped to
`[0.38, 0.52]`. The batch path used by the orchestrator compares against the
fixed `self.validator.threshold`.

```mermaid
flowchart LR
    S[aligned 112x112 source crop] --> SE[source_embedding<br/>512-d L2-normalised<br/>THE ANCHOR - never moves]
    A1[tier-1 variant] --> E1[embedding]
    A2[tier-2 variant] --> E2[embedding]
    A3[3DDFA / compositor variant] --> E3[embedding]
    SE -. anchor .-> D{cosine variant vs source<br/>at least 0.48}
    E1 --> D
    E2 --> D
    E3 --> D
    D -->|below| REJ[rejected<br/>total_variants_rejected]
    D -->|at or above| C{CVLFace secondary<br/>at least 0.40<br/>disabled: required false}
    C -->|below| REJ
    C -->|pass or unavailable| ACC[accepted<br/>appended to accepted_embs]
    ACC --> AGG[K-means sub-centres, FAISS]
    REJ --> NOTE[if zero accepted:<br/>no_valid_variants to review queue]
```

### 7.2 Why the anchor is the source embedding, not a running centroid

`accepted_embs` starts as `[source_embedding]` and grows, but the comparison
target never moves: every variant is scored against the *original* aligned
face.

A running centroid would drift. Each accepted variant pulls the centroid
slightly toward itself, which lowers the effective bar for the next variant in
the same direction; a chain of individually marginal warps can then walk the
accepted set away from the real person without any single comparison ever
failing. Anchoring on the immutable source makes the threshold mean the same
thing for the first variant and the fiftieth, and makes acceptance
order-independent and reproducible under `pipeline.random_seed: 42`.

The same reasoning drives `aggregation.weight_mode: "source_sim"` (BUG-03 fix),
which weights embeddings by similarity to `emb_matrix[0]` — the source — rather
than to the centroid. See
[`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md).

### 7.3 CVLFace secondary validator

`hub/cvlface_validator.py` wraps a CVLFace AdaFace ViT-Base KPRPE model
(`cvlface.model_cache_dir: ./models/cvlface_adaface_vit_base_kprpe_webface12m/`)
as a *second, independent* embedding space. Its purpose is deliberately
asymmetric: `batch_validate_secondary` only ever rejects candidates the primary
validator already accepted — that is, primary-space false positives. Two
independently trained recognizers are unlikely to make the same mistake on the
same warped variant, so requiring agreement removes primary-space artefacts
without loosening anything.

- Deployed threshold `cvlface.threshold: 0.40` (the class default `0.25` is
  deliberately loose and is *not* the active value).
- `cvlface.required: false` — **currently disabled**, because the CVLFace
  weights / Hugging Face custom-code load is unavailable in this environment.
- When unavailable, `is_available()` returns `False` and
  `batch_validate_secondary` is a full pass-through returning
  `(candidates, [])`; the orchestrator skips the secondary comparison entirely.

So the filter as deployed today is the single 0.48 primary test.

### 7.4 Downstream of the filter

`pipeline.min_valid_variants: 10` is an **alert, not a gate**. A student with
fewer accepted variants is still enrolled — the `k` sub-centres are padded from
whatever exists — but the student is recorded in
`stats["low_variant_students"]` and through `audit.log_low_variant_alert`, so a
thin enrolment is visible in the bundle rather than only in a log line that
scrolls past.

Only `num_accepted == 0` fails the student, with the review-queue reason
`no_valid_variants: every augmented variant failed the identity-similarity check`.

**Verified:** 98.6% of augmented variants pass the identity filter, at **44.7
accepted variants per student**.

---

## 8. Restoration and its rollback guardrail

```mermaid
flowchart TD
    Q{"quality.status == FLAG?"} -->|no| SKIP["skip restoration"]
    Q -->|yes| CF["CodeFormer restore<br/>fidelity_weight 0.7"]
    CF --> EMB["embed restored crop"]
    EMB --> CMP["cos(e_restored, e_original)"]
    CMP --> G{"drop > max_similarity_drop<br/>0.03?"}
    G -->|yes| RB["rollback to original"]
    G -->|no| USE["use restored crop"]

    subgraph WARN["Inverted in the low-resolution regime"]
        W1["e_original is already noise<br/>cos ~0.16 to the true identity"]
        W2["Guardrail rewards staying<br/>close to that noise"]
        W3["A restoration that actually<br/>recovered identity moves AWAY<br/>and is therefore rejected"]
        W1 --> W2 --> W3
    end

    G -.-> WARN

    style USE fill:#d4edda,stroke:#155724
    style WARN fill:#f8d7da,stroke:#721c24
```

The guardrail measures **change**, not **correctness**. It is sound for mildly blurred enrollment
photos, where the original embedding is already near-correct. It is actively misleading for small
classroom faces. Validating against the **enrolled template** instead would measure the right thing.

`pipeline/restoration.py` implements CodeFormer-based restoration
(`fidelity_weight: 0.7`, with a 0.7 minimum enforced in
`FaceRestorer.__init__` via `max(0.7, fidelity_weight)`). GFPGAN is explicitly
excluded: it hallucinates facial features that break identity embeddings, while
CodeFormer's discrete codebook plus fidelity weight does not.

Config (`restoration:` block): `enabled: false`,
`model_path: models/codeformer.pth`, `apply_on_status: "FLAG"`,
`max_similarity_drop: 0.03`, `fidelity_weight: 0.7`, `device: cuda`. It is
disabled by default because the dependency is not installable as documented —
`codeformer-pytorch` does not exist on PyPI, and released `basicsr` versions
import `torchvision.transforms.functional_tensor`, removed in
torchvision ≥ 0.17.

The orchestrator's guardrail, applied only when
`result.quality.status == self._restoration_apply_on`:

```python
restored_embedding = self.validator.get_embedding(rest_result.restored_face)
cosine_sim    = float(np.dot(source_embedding, restored_embedding))
identity_drop = 1.0 - cosine_sim
if identity_drop <= self._restoration_max_sim_drop:   # 0.03
    aligned_face = rest_result.restored_face          # accept
    source_embedding = restored_embedding
else:
    self.stats["restoration_rollback"] += 1           # roll back
```

### 8.1 Critical caveat — the guardrail is inverted in the low-resolution regime

**Read this before reusing restoration for small faces.**

The guardrail compares the restored embedding against the *original crop's*
embedding. That is sound only when the original embedding is a trustworthy
representation of the person — a FLAG-status but essentially valid enrollment
portrait, which is the case it was written for.

In a low-resolution regime it is not merely useless; it is **inverted**. If the
original crop is so degraded that its embedding is near-noise, then:

- a restoration that changed nothing keeps similarity ≈ 1.0 and **passes** the
  0.03 drop budget;
- a restoration that genuinely recovered identity must move the embedding
  *away* from the noisy original — that is what recovery means — so its
  similarity to the original falls, the drop exceeds 0.03, and it is **rolled
  back**.

The guardrail therefore selects for no-ops and rejects exactly the successes.
Any use of restoration for small faces must instead validate the restored
embedding **against the enrolled template** — the student's stored sub-centres,
the only reference that encodes the true identity — never against the degraded
source crop. See [`09-performance.md`](09-performance.md) for the small-face
regime in which this matters.

---

## 9. Gate summary table

| Gate | Measures | Threshold | Config key / constant | Outcome on failure |
|---|---|---|---|---|
| SCRFD detection | face present at all | `input_size=(640,640)`, `max_num=1`; CLAHE retry `clipLimit=2.0` | `models.detector`, `detector.mode` | `REJECT` → review queue (`detection_failed`) |
| Detection confidence | SCRFD score | reject `< 0.75`; retry band `[0.65, 0.75)` forces FLAG; flag `< 0.85` | `CONFIDENCE_REJECT` / `_RETRY` / `_FLAG` | `REJECT` reason `low_detection_confidence` |
| Face area ratio | bbox area / frame area | reject `< 0.10`; flag `< 0.15` | `FACE_RATIO_REJECT` / `FACE_RATIO_FLAG` | `REJECT` reason `face_too_small` |
| Face-level blur | Laplacian variance | flag `< 50.0` | `BLUR_SCORE_FLAG` | `FLAG` (also the restoration trigger) |
| Face-level yaw | normalised eye-to-nose offset | reject `> 2.5`; flag `> 1.5` | `YAW_REJECT` / `YAW_FLAG` | `REJECT` reason `extreme_side_profile` |
| Face-level pitch | eye-nose / nose-mouth ratio | reject `> 2.0` or `< 0.5` | `PITCH_DOWN_REJECT` / `PITCH_UP_REJECT` | `REJECT` reason `extreme_pitch_down` / `extreme_pitch_up` |
| Degenerate-crop guard | mean pixel of the 112×112 crop | reject `< 5.0` or `> 250.0` | inline in `preprocess()` | `REJECT` → review queue |
| MediaPipe guardrail | blendshapes: blink, jawOpen, mesh presence | blink L **and** R `> 0.65`; `jawOpen > 0.80`; no blendshapes | `models/face_landmarker.task` | `REJECT` → review queue |
| MiniFASNet liveness | printed / screen / real class | `argmax != 2` | `models/minifasnet_v2.onnx` | class 0 → `REJECT`; class 1 → `REVIEW` |
| Source resolution (face-aware) | face region vs recognizer input | reject frame side `< 112` or `face_side < 112`; flag `face_side < 168`; advisory frame `< 300_000 px` only when unmeasured | `_EMBEDDING_INPUT_SIDE`, `_ASSUMED_FACE_FRAME_FRACTION` | `REJECT` / `FLAG`, escalated by `_worst_status()` |
| Source lighting | mean/std brightness, dark & bright pixel fractions | reject `mean < 50` or `> 220`; flag `mean < 80` / `> 200`, `std < 25`, dark `> 0.4`, bright `> 0.4` | `check_lighting` | `REJECT` / `FLAG` via `_worst_status()` |
| Source blur | Laplacian variance | reject `< 50`; flag `< 100` | `check_blur` | `REJECT` / `FLAG` |
| Occlusion (EAR) | eye aspect ratio, lip spread, ROI variance | reject `EAR < 0.20`; flag `EAR < 0.25`, asymmetry `< 0.5`, lip spread `< 0.005`, ROI `std < 20` | `check_occlusion` | `REJECT` / `FLAG` |
| Pose (solvePnP) | yaw / pitch / roll in degrees | reject `\|yaw\|>35`, `\|pitch\|>30`, `\|roll\|>25`; flag `\|yaw\|>15`, `\|pitch\|>20`, `\|roll\|>10` | `check_pose` | `REJECT` / `FLAG` |
| Identity filter (primary) | cosine(variant, source) | `>= 0.48` | `pipeline.identity_check_threshold` | variant discarded; zero accepted → `no_valid_variants` → review queue |
| Identity filter (secondary) | cosine in the CVLFace space | `>= 0.40`, currently disabled | `cvlface.threshold`, `cvlface.required: false` | variant discarded (pass-through while disabled) |
| Restoration rollback | `1 - cosine(source, restored)` | `<= 0.03` | `restoration.max_similarity_drop`, `restoration.apply_on_status: "FLAG"` | restored face discarded, original kept |
| Variant-count alert | accepted variants per student | `< 10` | `pipeline.min_valid_variants` | alert only — the student is still enrolled |

---

## 10. Enrollment versus the classroom probe regime

```mermaid
flowchart LR
    subgraph E["Enrollment — controlled"]
        E1["476x476 ID portrait"] --> E2["face fills most of frame"]
        E2 --> E3["cos 0.9449 mean<br/>100% above 0.48"]
    end
    subgraph C["Classroom — uncontrolled"]
        C1["1600x1200 wide shot"] --> C2["90% of faces under 60 px"]
        C2 --> C3["cos 0.2483 mean<br/>9.4% above 0.48"]
    end
    E3 --> SAME["Identical models,<br/>index and threshold"]
    C3 --> SAME
    SAME --> CONC["The gate is not the problem.<br/>Pixels on the face are."]

    style E3 fill:#d4edda,stroke:#155724
    style C3 fill:#f8d7da,stroke:#721c24
    style CONC fill:#fff3cd,stroke:#856404
```

The gates above govern *enrollment*, where the input is a controlled ID
portrait. The runtime probe regime is a different problem and is recorded here
only for contrast — do not transfer these numbers back into enrollment
expectations.

Verified real classroom run: **342 detected faces, mean top-1 cosine 0.2483,
with only 9.4% reaching 0.48.** By face size:

| Face size | Pass rate at 0.48 |
|---|---|
| `< 40 px` | 0% |
| `40–60 px` | 6.9% |
| `60–80 px` | 63.3% |
| `> 120 px` | 100% |

**90% of detected classroom faces are under 60 px.** Sweeping the detector
`input_size` across 640 / 1024 / 1280 / 1600 moved detections from 144 to 148
faces and produced **zero** additional faces at or above 60 px. The binding
constraint is source resolution, not detector configuration — and per §8.1,
restoration is not a fix for it under the current guardrail.

See [`09-performance.md`](09-performance.md) and
[`11-testing-and-verification.md`](11-testing-and-verification.md) for the runs
behind these figures.
