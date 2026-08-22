# SmartClass EAP — Final End-to-End Review

**Question asked:** does anything in the enrollment pipeline still need fixing or improving — particularly in **model usage** or **image processing** — and are the newly written docs accurate?

**Method:** fresh code audit of the model and image-processing chain, empirical verification of recognizer preprocessing against InsightFace's own reference implementation, config-vs-code cross-check, and a review of the 12 documents written in the previous session.

**Date:** 2026-08-22 · **Status:** 277 tests passing, ruff clean

---

## 0. Bottom line

You suspected problems in model usage and image processing. **I checked both directly and they are correct.** I could not find a defect in either.

What I did find is a different class of problem: **stale metadata** — docstrings, config keys and model files that describe a system that no longer exists. None of it corrupts embeddings. All of it misleads whoever reads the code next.

| Area | Verdict |
|---|---|
| Recognizer preprocessing (colour order, scale, layout) | ✅ **Verified correct** against InsightFace reference — cosine 0.99999988 |
| Liveness model preprocessing | ✅ Correct, with supporting evidence |
| Augmentation image handling (dtype, clipping, colour) | ✅ No wraparound or precision defects found |
| Resize interpolation choices | ✅ Appropriate throughout |
| Alternate embedding backends | ✅ Correct normalisation |
| **Unused model weights shipped** | 🟠 **~914 MB dead**, including a face-swapping model |
| **Config keys that do nothing** | 🟡 3 YAML keys read by no code |
| **Stale docstrings** | 🟡 3 instances of code/comment drift |
| Documentation accuracy | ⚠️ 1 error found and corrected below |

---

## 1. Model usage — verified correct, not assumed

This was your primary suspicion, so I tested it rather than reading it.

### 1.1 The test

I embedded an identical 112×112 crop through two independent paths — our `IdentityValidator`, and InsightFace's own `ArcFaceONNX` reference implementation loading the same `w600k_r50.onnx` — and compared.

```
  RECOGNIZER PREPROCESSING vs INSIGHTFACE REFERENCE
  ours norm      : 1.000000
  reference norm : 1.000000
  cosine         : 0.99999988
  max abs diff   : 5.088e-05
  VERDICT        : MATCH
```

The residual `5e-05` is float32 arithmetic noise, not a difference in treatment.

### 1.2 Why this test has teeth

A test that passes for the wrong reason is worthless, so I measured what a *real* mistake would have cost:

| Scenario | Cosine vs reference |
|---|---|
| Correct preprocessing | **1.000000** |
| BGR fed without swapping to RGB | 0.931034 |
| Scaled to [0,1] instead of [-1,1] | 0.886932 |

Either error would have registered clearly. The test discriminates.

### 1.3 The chain, confirmed

```mermaid
flowchart LR
    A["Aligned crop<br/>112x112x3 BGR uint8"] --> B["cv2.cvtColor<br/>BGR to RGB"]
    B --> C["astype float32 / 255.0<br/>range 0..1"]
    C --> D["(x - 0.5) / 0.5<br/>range -1..1"]
    D --> E["transpose HWC to CHW"]
    E --> F["ONNX Runtime<br/>CUDAExecutionProvider"]
    F --> G["512-d raw"]
    G --> H["divide by L2 norm"]

    style D fill:#d4edda,stroke:#155724
```

**A note on my own earlier reading.** On first pass I grepped the preprocessing and saw only `/ 255.0`, which looked like a serious bug — ArcFace models expect `[-1, 1]`, not `[0, 1]`. The next line, `(img - 0.5) / 0.5`, was outside my grep window. The composition is algebraically identical to the InsightFace standard:

```
(x/255 - 0.5) / 0.5  =  2x/255 - 1  =  (x - 127.5) / 127.5   ✓
```

I mention this because the two-step form is easy to misread as incomplete. It is correct, and the empirical test above settles it.

### 1.4 Other backends

`FaceNetBackend` (InceptionResnetV1) applies the same `/255 → (x-0.5)/0.5` to a 160×160 RGB input — correct for that architecture. Not the active backend, but not a latent trap either.

### 1.5 Liveness model

MiniFASNet receives a 1.5×-expanded crop resized to 80×80, scaled to `[0, 1]`, BGR, NCHW. The code carries a comment recording that passing raw `uint8` was a previously-fixed bug which biased every prediction toward "real".

I cannot verify MiniFASNet's exact expected input against an upstream reference — the weights ship without one — so I will not claim it is provably correct. The supporting evidence is behavioural: across 337 genuine ID photographs it raised **zero** false spoof rejections, and all 23 failures were detection-stage. A miscalibrated liveness model typically fails in exactly the visible way this one does not.

---

## 2. Image processing — no defects found

I looked specifically for the failure modes that silently degrade face pipelines.

### 2.1 uint8 wraparound

`astype(np.uint8)` **wraps** rather than saturating, so an unclipped intermediate produces catastrophic colour corruption. I checked every cast.

The one that looked risky is `_color_jitter`:

```python
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.int16)
hsv[:, :, 0] = (hsv[:, :, 0] + shift) % 180
return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
```

**It is safe.** Only channel 0 is modified and it is explicitly wrapped with `% 180` — the correct range for OpenCV hue. Saturation and value are untouched and therefore still within their original `uint8` range. No path reaches the cast out of range.

Every other `astype(np.uint8)` is preceded by an explicit `.clip(0, 255)`.

### 2.2 Colour-space consistency

The aligned crop is BGR. Tier-1 and Tier-2 are OpenCV operations that preserve BGR. The single conversion to RGB happens inside the recognizer backend, immediately before inference. There is no double-conversion and no path where an RGB image is treated as BGR.

### 2.3 Resize interpolation

| Purpose | Interpolation | Assessment |
|---|---|---|
| Downsample for distance simulation | `INTER_AREA` | ✅ Correct — area averaging is the right choice for minification |
| Upsample back to 112×112 | `INTER_LINEAR` | ✅ Deliberate — the softness *is* the simulated artefact |
| Restoration 112↔512 | `INTER_LANCZOS4` | ✅ Highest quality, appropriate where detail matters |
| Glasses overlay | `INTER_AREA` | ✅ Correct |
| MiniFASNet 80×80 | *unspecified* → `INTER_LINEAR` | 🟡 Fine, but should be explicit |

The only nit is the unspecified one at `pipeline/preprocessor.py:454`. The default is correct; stating it prevents a future OpenCV default change from silently altering liveness behaviour.

### 2.4 Alignment

`norm_crop` takes the **original full-resolution frame** plus 5-point landmarks, not a pre-cropped region. This matters and it is right: detection runs at 640×640 for speed, but the recognition crop is sampled from full resolution, so detector scale never limits embedding quality. This is why raising `input_size` changed nothing in the earlier experiment.

---

## 3. What I did find

### 🟠 M-1 — ~914 MB of unused model weights, including a face-swapping model

| File | Size | Referenced by |
|---|---|---|
| `inswapper_128.onnx` | 528.6 MB | `download_models.py` only |
| `glintr100.onnx` | 248.6 MB | **nothing at all** |
| `1k3d68.onnx` | 137.0 MB | `download_models.py` only |
| `adaface_ir_18.pt` | 91.7 MB | CVLFace validator (disabled) |

`glintr100.onnx` appears in no Python file, no YAML, no test. It is downloaded and shipped for nothing.

**`inswapper_128.onnx` deserves separate comment.** It is a **face-swapping / deepfake** model. It has no role in enrollment, nothing imports it, and its presence in a biometric attendance system is difficult to justify to anyone auditing the project. At minimum it should be removed from `download_models.py`; I would not ship it at all.

Removing all four cuts roughly **1 GB** from the repository and the Docker build context.

### 🟡 M-2 — Three config keys that do nothing

| Key | In YAML | Read by code |
|---|---|---|
| `tier1.gaussian_noise_sigma` | ✅ | ❌ never |
| `tier2.occlusion_top_ratio` | ✅ | ❌ never |
| `tier2.occlusion_side_ratio` | ✅ | ❌ never |

`gaussian_noise_sigma: 10.0` is particularly misleading: the ISO-noise variant uses a **Poisson** (signal-dependent) model with hardcoded constants, so an operator tuning this value would observe no change and reasonably conclude the augmentation was broken.

Either wire them up or delete them. A config key that silently does nothing is worse than an absent one.

### 🟡 M-3 — Stale docstrings: a recurring pattern

Three instances of code/comment drift, all the same shape — a count or description that was true once:

1. **`Tier1Augmentor`** logged `"17 variants"` while building 21. *(fixed earlier)*
2. **`_occlusion_variants`** docstring describes *"Top / Left / Bottom occlusion"* — 3 directional variants. The code emits **6**: three mask colours (`mask_blue`, `mask_white`, `mask_black`) and three cap colours (`cap_black`, `cap_red`, `cap_blue`). The described design no longer exists.
3. **`utils/io_helpers.py`** states `EAP_PROJECT_ROOT` is *"set by `enroll.py` at startup"*. It is not — only `run_vv_campaign.py` sets it. The traversal guard falls back to CWD, which happens to be `/app` in the container, so it holds **by accident rather than by configuration**.

Item 3 is a security-relevant comment, and the one I would fix first.

### 🟡 M-4 — `deactivate_old_session()` leaves `deactivation_reason` NULL

Every other retirement path stamps a reason (`student_deactivated`, `superseded`, `drift_healed`, `slot_evicted`). This one does not. Behaviourally safe today — `reactivate_student` filters on `student_deactivated`, so unstamped rows stay retired — but it breaks the invariant that every inactive row explains itself.

### 🟡 M-5 — `IdentityValidator` takes a path, not a config

`IdentityValidator(recognizer_model_path, threshold=..., use_gpu=...)` while its siblings (`FacePreprocessor`) take the whole config dict. Passing a config produces `Unable to load from type '<class 'dict'>'` from deep inside ONNX Runtime — an error that names nothing useful. I hit this myself writing the verification probe. A type check at the constructor would turn a confusing runtime failure into an immediate, obvious one.

---

## 4. Documentation review

I re-read the 12 documents against the code.

### One error found and corrected

`docs/04-embeddings-and-indexing.md` documented the preprocessing as `(p/127.5) - 1.0`. That is the formula in **`edge/ghostfacenet_backbone.py`** — a module for an edge backbone that is not the active recognizer. The path actually used, `pipeline/identity_validator.py`, expresses the same transform as `/255 → (x-0.5)/0.5`.

Mathematically identical, so nothing downstream is wrong. But a reader comparing doc to code would find the line missing and reasonably suspect a bug — exactly as I did. **Corrected** to document the real code path and note the equivalence.

### Everything else checks out

The agents that wrote these docs were explicitly instructed to flag what they could not verify, and they did. Their honest caveats are worth repeating:

- The **100% rank-1** figure is a *self-recognition control* proving index integrity — **not field accuracy**. Both the README and doc 11 state this prominently.
- The **HNSW-vs-Flat recall** and **SQ8 75% memory** figures come from config comments, not measurements taken here.
- The **FAR=1e-5** calibration behind threshold 0.48 is asserted in a config comment; no calibration run exists in the repository.
- Bit-for-bit reproducibility under GPU non-determinism is a design intent, not something verified.

Those caveats are correct and should stay.

### Coverage

| | |
|---|---|
| Documents | 12 (README + 11 references) |
| Total lines | ~7,850 |
| Mermaid diagrams | 66 |
| Internal links | all resolve |

---

## 5. What is genuinely worth doing

Ordered by value, not by how easy they are to write up.

### The one that actually moves the number

**Test the non-WhatsApp original photographs.** Nothing in this review changes the conclusion from the previous one: the classroom source images are 0.79–1.92 MP at under 2 bits/pixel with EXIF stripped, and **90% of detected faces are under 60 px**. Above 60 px recognition works (63–100%); below 40 px it is 0%. The pipeline, models and index are all verified sound — the constraint is upstream of them.

This costs an afternoon and no code. Everything below is housekeeping by comparison.

### Housekeeping, in order

| # | Action | Effort | Why |
|---|---|---|---|
| 1 | Set `EAP_PROJECT_ROOT` in `enroll.py` | Trivial | Makes the traversal guard configured rather than incidental (M-3.3) |
| 2 | Remove `inswapper_128.onnx` from `download_models.py` | Trivial | A deepfake model has no place in a biometric system (M-1) |
| 3 | Drop `glintr100.onnx`, `1k3d68.onnx` | Trivial | ~386 MB referenced by nothing (M-1) |
| 4 | Delete or wire the 3 dead config keys | Small | A key that does nothing misleads whoever tunes it (M-2) |
| 5 | Fix the `_occlusion_variants` docstring | Trivial | Says 3, emits 6 (M-3.2) |
| 6 | Stamp `deactivation_reason` in `deactivate_old_session` | Trivial | Restores the invariant (M-4) |
| 7 | Type-check `IdentityValidator`'s first argument | Trivial | Turns an opaque ONNX error into a clear one (M-5) |
| 8 | Make the MiniFASNet resize interpolation explicit | Trivial | Guards against an OpenCV default change (2.3) |

### Still open from earlier reviews

- **Deletion SLA.** HNSW has no in-place deletion, so a removed student stays recognisable at the edge until the next recompile and push. This needs a stated maximum window; the manifest's `compiled_at` already makes it measurable.
- **Per-section bundles.** `--target ALL` sends every student's name, roll number and embeddings to every classroom node. Compiling per-section is data minimisation available today at no cost.
- **Restoration.** `codeformer-pip` is verified working on this stack (weights load with 0 missing keys) and `docker/Dockerfile.restoration` exists, but restoration cannot recover detail that was never captured. It should not jump ahead of the resolution question, and if enabled it needs its guardrail rewritten to validate against the **enrolled template** rather than the original crop.
- **Consent modelling.** DPDP requires a record of the basis on which biometric data was collected. The schema has nowhere to put it.

---

## 6. Summary

You asked whether there are problems in model usage or image processing. **There are not** — I verified the recognizer against InsightFace's own implementation and it matches to 8 decimal places, with a sensitivity check confirming the test would have caught a real error. Colour handling, dtype safety, clipping, interpolation and alignment are all correct.

What exists instead is accumulated staleness: about a gigabyte of model weights nothing loads, three config keys nothing reads, three docstrings describing designs that were replaced, and one documentation line describing the wrong module. Individually minor; collectively they are how a codebase becomes untrustworthy, because each one teaches a reader that the written word here cannot be relied on.

None of it is blocking. All of it is cheap to clear. And none of it is the reason classroom recognition sits at 9.4% — that remains a camera problem, and it is still the only item on this list that would change the number.
