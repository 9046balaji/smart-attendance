# 03 — Augmentation: Tier 1 and Tier 2

> **Scope.** How SmartClass EAP turns **one** ID portrait into ~45 accepted, identity-preserving
> variants. This is the mathematical reference for `pipeline/tier1_classical.py`,
> `pipeline/tier2_pose.py` and the unenabled `pipeline/tier2_3ddfa.py`.
>
> **Siblings.** [`01-architecture.md`](01-architecture.md) (where the stage sits) ·
> [`02-enrollment-pipeline.md`](02-enrollment-pipeline.md) (stage ordering and orchestration) ·
> [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md) (what happens to accepted variants) ·
> [`06-quality-and-validation.md`](06-quality-and-validation.md) (the identity filter that disposes) ·
> [`09-performance.md`](09-performance.md) (cost of this stage).

---

## 1. The contract

Augmentation **proposes**; validation **disposes**.

Every function in this document takes an aligned `112x112x3` BGR `uint8` crop and returns another
`112x112x3` BGR `uint8` image. Nothing here decides what gets enrolled. Each produced image is a
*candidate*; the identity filter in `pipeline/identity_validator.py` embeds it, computes cosine
similarity against the source embedding, and keeps it only if
`similarity >= pipeline.identity_check_threshold` (**0.48** in `config/eap_config.yaml`, calibrated
at FAR = 10^-5). An augmentation that distorts identity is therefore not a correctness bug in the
augmentor — it is a candidate that gets thrown away.

**Measured outcome:** **44.7 accepted variants/student**, a **98.6% accept rate**, across
**337 students**.

### Stage flow

```mermaid
flowchart TD
    A["Aligned source crop<br/>112x112x3 BGR uint8"] --> S["source_raw / source_restored<br/>(candidate #1)"]
    A --> T1["<b>Tier-1 classical</b><br/>Tier1Augmentor.augment()<br/>ThreadPoolExecutor(max_workers=4)"]
    A --> T2["<b>Tier-2 pose/geometry</b><br/>Tier2PoseSynthesizer.augment()<br/>MediaPipe FaceLandmarker"]
    A -.->|"use_3ddfa: false"| T3["<b>tier2_3ddfa</b> (unenabled)<br/>Tier2ExtremePoseSynthesizer<br/>yaw +/-45, +/-60 deg"]

    T1 --> C["all_candidates<br/>(orchestrator.py)"]
    T2 --> C
    T3 -.-> C
    S --> C

    C --> V{"Identity filter<br/>cos(e_src, e_var) >= 0.48"}
    V -->|pass| ACC["Accepted set<br/>44.7 variants/student<br/>98.6% accept rate"]
    V -->|fail| DROP["Discarded"]
    ACC --> AGG["Aggregation to sub-centers to FAISS<br/>see 04-embeddings-and-indexing.md"]
```

Wiring lives in `EnrollmentOrchestrator` (`pipeline/orchestrator.py`): `all_candidates` starts as
`[(source_tag, aligned_face)]`, then `self.tier1.augment(...)` is extended in, then
`self.tier2.augment(aligned_face, quality_flagged=...)`, then the 3DDFA and compositor paths if
enabled. Each tier is wrapped in `self.profiler.time_stage("tier1_augment" / "tier2_augment" /
"3ddfa_v2_augment")`.

### Cost

| Stage | Share of wall-clock | Mean per student |
|---|---|---|
| Tier-1 | 0.5% | 5.8 ms |
| Tier-2 | 0.9% | 10.1 ms |
| Embedding + validation | 87.8% | — |

Augmentation is **not** the bottleneck. Optimising a Tier-1 kernel buys nothing; the ResNet-50
recognizer dominates. See [`09-performance.md`](09-performance.md).

---

## 2. Tier-1 — classical photometric/geometric (21 variants)

`pipeline/tier1_classical.py`. OpenCV + NumPy only, no models, no network.

The canonical list is `Tier1Augmentor._OP_NAMES`, a 21-element tuple, and
`Tier1Augmentor.variant_count` returns `len(self._OP_NAMES)`. The startup log line derives its count
from that property. This matters: a **stale hardcoded `17`** in the log previously misreported the
pipeline's capacity while 21 variants were actually being emitted. A test now asserts
declared == emitted.

Config comes from the `tier1:` block of `config/eap_config.yaml`, filtered through
`Tier1Config.__dataclass_fields__` in the orchestrator — **only keys that are dataclass fields are
applied**, so a typo'd YAML key is silently ignored and the dataclass default stands.

### 2.1 Grouping by what is simulated

```mermaid
flowchart LR
    ROOT["21 Tier-1 variants"] --> ILL["<b>Illumination</b> (7)"]
    ROOT --> GEO["<b>Geometry</b> (3)"]
    ROOT --> SEN["<b>Sensor</b> (3)"]
    ROOT --> CMP["<b>Compression</b> (2)"]
    ROOT --> OCC["<b>Occlusion</b> (2)"]
    ROOT --> DST["<b>Distance</b> (2)"]
    ROOT --> COL["<b>Colour / WB</b> (2)"]

    ILL --- I1["brightness_up<br/>brightness_down<br/>clahe_contrast<br/>histogram_stretch<br/>side_window_left<br/>side_window_right<br/>fluorescent_tint"]
    GEO --- G1["rotate_left<br/>rotate_right<br/>flip_horizontal"]
    SEN --- S1["iso_noise<br/>motion_blur<br/>gaussian_blur"]
    CMP --- C1["jpeg_compress<br/>codec_cascade"]
    OCC --- O1["random_erasing<br/>cutout"]
    DST --- D1["downscale_upscale<br/>distance_subpixel"]
    COL --- L1["grayscale<br/>color_jitter"]
```

(`fluorescent_tint` is counted under illumination and `grayscale` under colour; both are
channel-space photometric ops. The grouping is descriptive, not a code structure.)

### 2.2 Variant table

Config key column: `tier1.<key>` means the value is settable from `config/eap_config.yaml`;
*hardcoded* means the constant lives in the method body and is **not** config-exposed.

| Variant | Simulates | Key parameters | Config key |
|---|---|---|---|
| `brightness_up` | Bright overhead / window-lit classroom | `gamma = 1.4` | `tier1.brightness_up_gamma` |
| `brightness_down` | Dim room, evening class | `gamma = 0.7` | `tier1.brightness_down_gamma` |
| `rotate_left` | Head tilt (in-plane roll) | `theta = -15.0 deg`, `BORDER_REPLICATE` | `tier1.rotate_left_deg` |
| `rotate_right` | Head tilt, other side | `theta = +15.0 deg` | `tier1.rotate_right_deg` |
| `flip_horizontal` | Mirror / lateral invariance | none (guard is downstream) | — (`flip_similarity_min` = 0.70, dataclass only) |
| `gaussian_blur` | Soft focus, mild distance | `k = 3x3`, `sigma = 1.0` | `tier1.blur_kernel_size`, `tier1.blur_sigma` |
| `jpeg_compress` | Low-bitrate CCTV stream | `Q = 60` | `tier1.jpeg_compress_quality` |
| `grayscale` | B&W CCTV / IR night mode | BGR->GRAY->BGR | *hardcoded* |
| `clahe_contrast` | One-sided shadow normalisation | `clipLimit = 3.0`, `tileGridSize = 8x8`, L channel of LAB | `tier1.clahe_clip_limit`, `tier1.clahe_grid_size` |
| `iso_noise` | High-ISO photon shot noise | Poisson, `noise_scale = 30.0` | *hardcoded* |
| `motion_blur` | Walking / turning student | `k = 7`, angle in {0,45,90,135} deg, seeded | *hardcoded* |
| `random_erasing` | Badge, phone, arm across face | ~20% of area, fill = `img.mean()` | *hardcoded* 0.20 (`random_erase_fraction` exists but is **not read**) |
| `color_jitter` | White-balance spread 2700K–6500K | hue shift in [-5, +5] OpenCV units (+/-10 deg) | *hardcoded* (`color_jitter_hue_max` = 10, unused) |
| `cutout` | Regularisation vs local-patch reliance | side = `0.22*w` ~ 24 px, fill = 0 | *hardcoded* 0.22 (`cutout_fraction` unused) |
| `downscale_upscale` | Back-row face on 1080p camera | `factor = 4` -> 28x28 -> 112 | `Tier1Config.downscale_factor` (default 4; no YAML key) |
| `codec_cascade` | IP-camera codec chain | JPEG Q75 -> WebP Q40 -> JPEG Q65 | *hardcoded* (`webp_quality` = 40, unused) |
| `histogram_stretch` | Backlit window + HDR recovery | LAB L-channel min-max stretch, guard `L_max - L_min > 10` | *hardcoded* |
| `distance_subpixel` | Back-bench 8–15 m from camera | 112 -> **24x24** -> 112 | *hardcoded* `target_res=24` |
| `side_window_left` | Left window, right side in shadow | linear gradient `1.3 -> 0.45` across `w` | *hardcoded* |
| `side_window_right` | Right window | gradient `0.45 -> 1.3` | *hardcoded* |
| `fluorescent_tint` | Cool fluorescent tubes | `G *= 1.08`, `B *= 1.05` | *hardcoded* |

> **Config-surface caveat.** The `tier1:` YAML block only contains 10 keys
> (`brightness_up_gamma`, `brightness_down_gamma`, `rotate_left_deg`, `rotate_right_deg`,
> `gaussian_noise_sigma`, `jpeg_compress_quality`, `clahe_clip_limit`, `clahe_grid_size`,
> `blur_kernel_size`, `blur_sigma`). Eleven of the 21 variants are therefore **not tunable from
> YAML** today. `gaussian_noise_sigma: 10.0` is present in both YAML and `Tier1Config` but no
> Tier-1 method reads it — `iso_noise` is Poisson, not additive Gaussian.

### 2.3 The transforms

#### Gamma correction — `_build_gamma_lut`, `_apply_gamma_lut`

A 256-entry `uint8` LUT is built once in `__init__` (`self._lut_bright`, `self._lut_dim`) and applied
with `cv2.LUT`, which is ~10x faster than per-pixel `pow`.

```
I_out = 255 * (I_in / 255)^(1/gamma)
```

LUT construction, verbatim:

```python
inv_gamma = 1.0 / gamma
table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype(np.uint8)
```

With `gamma = 1.4`, `1/gamma ~ 0.714`, so the exponent is < 1 and the curve is concave — mid-tones
lift more than highlights (`128 -> ~157`). With `gamma = 0.7`, `1/gamma ~ 1.429`, the curve is convex
and mid-tones sink (`128 -> ~95`). This is *not* an additive brightness shift; it matches the
non-linear sensor/display response, which is why the highlight end barely moves and clipping is
avoided.

**Limitation.** `.astype(np.uint8)` **truncates** rather than rounds, biasing every LUT entry down by
up to 1 LSB. Irrelevant at the embedding level, but worth knowing if you diff against a reference
implementation. Gamma is also global — it cannot model a directional light (that is what
`side_window_*` and Tier-2 illumination masks are for).

#### Rotation — `_rotate`

Rotation about the crop centre `c = (w/2, h/2) = (56, 56)`; for a 5-point-aligned crop the face
centre *is* the image centre.

```
M = [[  a,  b, (1-a)*c_x - b*c_y ],
     [ -b,  a, b*c_x + (1-a)*c_y ]],    a = s*cos(theta),  b = s*sin(theta),  s = 1.0
```

`cv2.getRotationMatrix2D(center, angle, 1.0)` then
`cv2.warpAffine(..., borderMode=cv2.BORDER_REPLICATE)`. Positive `theta` is counter-clockwise. Scale
is fixed at 1.0, so corners rotate out of frame and `BORDER_REPLICATE` smears edge pixels inward
rather than leaving black wedges — black corners would be an off-manifold artefact the recognizer has
never seen.

**Limitation.** +/-15 deg is *in-plane* roll only. It cannot represent yaw or pitch; the edge smear is
a visible artefact at the corners, and at larger angles it would dominate. Out-of-plane rotation is
Tier-2's job.

#### Horizontal flip — `_flip_horizontal`

`cv2.flip(img, 1)`, i.e. `I'(x, y) = I(w - 1 - x, y)`.

ArcFace-family embeddings are largely flip-invariant, so this is usually free coverage. The
`flip_similarity_min = 0.70` field exists on `Tier1Config` as documentation of the intended guard,
but the method itself performs an unconditional flip — the **downstream identity filter at 0.48 is
the actual gate** (BUG-06). For a face with strong lateral asymmetry (a scar, a distinctive one-sided
feature) the flipped variant simply fails validation and is dropped.

#### Gaussian blur — `_gaussian_blur`

```
G(x, y) = (1 / (2*pi*sigma^2)) * exp( -(x^2 + y^2) / (2*sigma^2) )
I_out = I * G,   k = 3x3,  sigma = 1.0
```

Separable and applied by `cv2.GaussianBlur`. At `k = 3` with `sigma = 1.0` the discrete kernel is
close to `[0.25, 0.5, 0.25]` per axis — a mild low-pass. **Limitation:** a 3x3 kernel at 112x112 is a
very gentle defocus; real distance degradation is better covered by `downscale_upscale` and
`distance_subpixel`, which destroy information rather than merely smoothing it.

#### JPEG compression — `_jpeg_compress`

`cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 60])` then `cv2.imdecode`. In-memory only,
never touches disk. Introduces 8x8 DCT block quantisation error and 4:2:0 chroma subsampling loss —
exactly the artefact family of a low-bitrate CCTV keyframe. If encoding fails the method returns an
uncompressed copy (which then duplicates the source and is harmlessly filtered or aggregated).

#### Grayscale — `_to_grayscale_3ch`

```
Y = 0.299*R + 0.587*G + 0.114*B      (cv2.COLOR_BGR2GRAY)
```

then replicated back to 3 channels so the tensor shape stays `(112, 112, 3)` for the recognizer.
**Limitation:** it is a rank-1 projection of colour — the variant carries no chroma information, so
it cannot teach the model anything about colour robustness, only about surviving its absence.

#### CLAHE — `_apply_clahe`

Converts to LAB, applies CLAHE to **L only**, converts back — chroma is untouched, so contrast is
normalised without hue drift.

CLAHE partitions the image into an `8x8` tile grid (14x14 px tiles on a 112x112 crop) and equalises
each tile's histogram independently. The "contrast limited" part clips each tile histogram at
`clipLimit = 3.0` (x the mean bin height) and **redistributes** the clipped mass uniformly across all
bins before computing the CDF:

```
h_clipped[i] = min(h[i], clip)
excess       = sum_i (h[i] - h_clipped[i])
h_final[i]   = h_clipped[i] + excess / 256
T(i)         = 255 * sum_{j<=i} h_final[j] / N_tile
```

Tile boundaries are removed by bilinear interpolation between the four neighbouring tile transfer
functions. Without the clip, a flat tile (uniform cheek skin) would have its sensor noise amplified
into visible texture; `clipLimit = 3.0` bounds that gain.

**Limitation.** CLAHE is aggressive on 14x14 tiles — it can invent local texture and *reduce*
inter-region contrast that was genuinely identity-bearing. It is one of the variants most likely to
sit near the 0.48 threshold.

#### ISO noise — `_add_iso_noise`

Poisson (photon shot) noise, **not** additive Gaussian:

```
I_norm  = I / 255
I_noisy = Poisson(I_norm * lambda) / lambda,   lambda = noise_scale = 30.0
I_out   = clip(I_noisy * 255, 0, 255)
```

Because `Var[Poisson(k)] = k`, the noise standard deviation after dividing by lambda is
`sigma(I) = sqrt(I_norm / lambda)` — **signal-dependent**: bright pixels get proportionally *less*
relative noise, dark pixels more. That is exactly how a real sensor behaves and why this beats a
constant-sigma Gaussian for low-light CCTV. At `lambda = 30`, a mid-grey pixel (`I_norm = 0.5`) has
`sigma ~ sqrt(0.5/30) ~ 0.129`, about 33 grey levels — visible, realistic grain.

**Limitation.** Applied per channel post-demosaic, so it ignores CFA correlation and read noise; it
is a shot-noise model, not a full sensor model.

#### Motion blur — `_motion_blur`

A line kernel of length 7 rotated to a seeded angle (BUG-08 fix — it was fixed-horizontal before):

```
K0[3, :] = 1/7        (7x7, centre row filled)
M = getRotationMatrix2D((3.5, 3.5), angle, 1.0)
K = warpAffine(K0, M, (7, 7));   K <- K / sum(K)
I_out = I * K
```

`angle = rng.choice([0, 45, 90, 135])`. Renormalisation after the warp is essential: bilinear
interpolation during the kernel rotation does not preserve the sum, and an un-normalised kernel would
change global brightness as a side effect of blurring. Guarded by `if k_sum > 1e-8`.

**Limitation.** One angle per student per run (the seeded RNG picks one of four), and the blur is
uniform across the frame — real motion blur is spatially varying and often has a non-linear
trajectory.

#### Random Erasing vs Cutout — `_random_erasing` vs `_cutout`

These are **different transforms** and both are kept deliberately.

| | `random_erasing` | `cutout` |
|---|---|---|
| Region size | `side = sqrt(0.20 * h * w)` ~ **50 px** (20% of area) | `side = 0.22 * w` ~ **24 px** (~4.8% of area) |
| Fill value | `int(img.mean())` — the face's own mean intensity | **0** (black) |
| Simulates | A physical object (badge, phone, forearm) in front of the face | Feature-dropout regularisation |
| Effect | Plausible occluder at plausible luminance | Hard, high-contrast hole with a strong edge |

```
Random Erasing:  I'(x, y) = mean(I)   for (x, y) in R,  |R| ~ 0.20 * H * W
Cutout:          I'(x, y) = 0         for (x, y) in R,  |R| ~ 0.048 * H * W
```

Both draw the top-left corner from the seeded child RNG:
`x0 = rng.randint(0, max(1, w - side))`, same for `y0`, guaranteeing the block stays in bounds.

**Limitation.** Random erasing's neutral-grey fill has zero texture, which is not what a real badge or
hand looks like; cutout's black block is deliberately unphysical (that is the point of the
regulariser) and is the variant most likely to be rejected when it lands squarely on both eyes.
Neither is landmark-aware — placement is uniform, so neither is guaranteed to hit an informative
region.

#### Downscale/upscale — `_downscale_upscale`

```
factor = 4  ->  small_size = max(8, 112 // 4) = 28
112x112 --INTER_AREA--> 28x28 --INTER_LINEAR--> 112x112
```

`INTER_AREA` down (proper box-filter decimation, no aliasing) then `INTER_LINEAR` up (introduces the
characteristic bilinear softness of an upscaled small detection). This reproduces a back-row student
whose face occupies ~28 px on a 1080p sensor.

#### Sub-pixel distance — `_distance_subpixel_downsample`

The extreme case, `target_res = 24`:

```
112x112 --INTER_AREA--> 24x24 --INTER_LINEAR--> 112x112
```

At 24x24 the inter-ocular distance is roughly 10 px — near the information floor for face
recognition. Simulates a back-bench student 8–15 m from the camera. Note the method **hardcodes the
112 output size** rather than reading the input shape, so it is only correct for 112x112 inputs
(which `_validate_input` enforces for the whole class anyway).

**Limitation.** Down-then-up is *not* the same as actually imaging a small face: it lacks the optical
PSF, the sensor noise floor at low signal, and the codec's behaviour on a small block. It is an
information-destruction proxy, and the hardest Tier-1 variant to keep above the identity threshold.

#### Codec cascade — `_codec_cascade`

```
I -> JPEG(Q=75) -> WebP(Q=40) -> JPEG(Q=65) -> I'
```

Three encode/decode round trips with two *different* codec families: JPEG contributes 8x8 DCT block
artefacts, WebP contributes its own predictive/transform artefacts. Real IP cameras chain encoders
(capture -> stream -> NVR re-encode), and the compound artefact is not the same as a single hard
compression. Each step has an `ok` guard that returns the best result so far on encoder failure —
notably, if OpenCV is built without WebP support this silently degrades to a JPEG-only variant.

#### Histogram stretch — `_histogram_stretch`

Linear min-max stretch of the LAB **L** channel only:

```
L' = (L - L_min) / (L_max - L_min) * 255,   applied only if L_max - L_min > 10
```

The guard prevents a nearly-flat channel from being blown up into pure noise. Simulates a phone/HDR
pipeline recovering a backlit, under-exposed face.

**Limitation.** Two outlier pixels (one specular highlight, one deep shadow) pin `L_min`/`L_max` and
neutralise the stretch — a percentile-based stretch would be more robust.

#### Side-window shadow — `_side_window_shadow`

A separable horizontal illumination ramp:

```
g(x) = linspace(1.3, 0.45, w)              # left_bright
I'(x, y, c) = clip( I(x, y, c) * g(x), 0, 255 )
```

`right_bright` uses `linspace(0.45, 1.3, w)`. The gradient is broadcast over rows and channels via
`reshape(1, w, 1)`. Left edge is boosted 30%, right edge cut to 45% — a strong but realistic
lecture-hall window contrast.

**Limitation.** A linear ramp in image space is a crude stand-in for an inverse-square falloff from a
finite light source, and it ignores face geometry entirely — a real side light casts a hard nose
shadow, which a multiplicative 1-D ramp cannot produce. Tier-2's SQI variants attack the same domain
gap from the opposite direction.

#### Fluorescent tint — `_fluorescent_tint`

```
B *= 1.05,  G *= 1.08,  R *= 1.00,   then clip to [0, 255]
```

(Channel order is BGR, so index 0 is blue and index 1 is green.) A green-blue cast at a modest gain —
a channel-wise diagonal white-balance matrix, i.e. a von Kries adaptation with fixed coefficients.

#### Colour jitter — `_color_jitter`

Hue rotation in HSV. OpenCV's 8-bit hue range is `[0, 179]` (half-degrees), so +/-10 real degrees is
+/-5 OpenCV units:

```
H' = (H + s) mod 180,   s = rng.randint(-5, 6) in {-5 ... +5}
```

The conversion goes through `int16` before the modulo so the addition cannot wrap in `uint8`, then
back to `uint8` for `COLOR_HSV2BGR`. S and V are untouched, so only chromaticity moves — luminance
structure, which the recognizer mostly relies on, is preserved.

**Limitation.** A pure hue rotation is not a physically correct illuminant change (a real colour
temperature shift is a channel-gain change, closer to `_fluorescent_tint`). And `s` can be drawn as 0,
in which case the variant is a bit-identical duplicate of the source.

### 2.4 Parallel execution

```mermaid
flowchart LR
    SRC["Aligned crop<br/>112x112 BGR"] --> Q["21 op closures<br/>each captures face.copy"]
    Q --> P{"ThreadPoolExecutor<br/>max_workers=4"}
    P --> W1["worker 1"]
    P --> W2["worker 2"]
    P --> W3["worker 3"]
    P --> W4["worker 4"]
    W1 --> C["Collect results<br/>shape must be 112x112x3"]
    W2 --> C
    W3 --> C
    W4 --> C
    C --> OUT["21 named variants"]
    C -.->|"op raised"| WARN["log.warning<br/>variant dropped, run continues"]

    style P fill:#e7f1ff,stroke:#0b5ed7
    style WARN fill:#fff3cd,stroke:#856404
```

Threads rather than processes because each op is an OpenCV/NumPy call that releases the GIL; the
image never leaves the process, so there is no pickling cost. A failure is logged at **WARNING**, not
DEBUG — at the default log level a variant failing for every student was previously invisible.

```python
with ThreadPoolExecutor(max_workers=4) as pool:
    futures = {name: pool.submit(fn) for name, fn in ops}
```

**Why threads and not processes.** Every Tier-1 op is a call into OpenCV or NumPy, both of which are
C/C++ extensions that **release the GIL** for the duration of the computation. Python-level bytecode
is only executed for the microseconds of the lambda dispatch; the actual convolutions, LUT
applications and codec round trips run concurrently on separate cores. Processes would give the same
parallelism but would require pickling a 112x112x3 array per op — pure overhead for work measured in
single-digit milliseconds.

**Why 4 and not `os.cpu_count()`.** `enroll.py` sets `OMP_NUM_THREADS=1` globally, so OpenCV's own
internal parallelism is disabled and each op is genuinely single-threaded — the pool is the only
source of parallelism. `max_workers=4` keeps memory bounded (4 in-flight copies) and avoids
oversubscribing against the ONNX Runtime session that dominates the rest of the pipeline. The code
comment is explicit: do not exceed physical core count.

**Thread isolation.** Each lambda captures `f=face.copy()` as a default argument, evaluated at list
construction time on the calling thread. No two workers share a buffer, and the input `face` is never
mutated.

**Failure visibility.** A failed variant is logged at `logger.warning`, not `debug`. This was a real
defect: at the default `INFO` level a variant that failed for *every* student was invisible, so the
augmentation set silently shrank while the run still reported success. Results are also shape-checked
(`img.shape == (112, 112, 3)`) before being appended.

**Class-level caveat.** `Tier1Augmentor` is documented as **not thread-safe across `augment()` calls**
— `self._rng` is mutated per call. Use one instance per thread if you parallelise at the student
level.

### 2.5 The seeded RNG scheme

```mermaid
flowchart TD
    SEED["config pipeline.random_seed = 42"] --> PAR["self._rng<br/>RandomState"]
    PAR --> SNAP["snapshot state<br/>before dispatch"]
    PAR --> BASE["child_seed_base =<br/>_rng.randint"]
    BASE --> R0["RandomState base+0<br/>iso_noise"]
    BASE --> R1["RandomState base+1<br/>motion_blur"]
    BASE --> R2["RandomState base+2<br/>random_erasing"]
    BASE --> R3["RandomState base+3<br/>color_jitter"]
    BASE --> R4["RandomState base+4<br/>cutout"]
    SNAP --> REST["restore state,<br/>advance exactly once"]
    REST --> NEXT["next student sees<br/>a deterministic stream"]

    style SEED fill:#d4edda,stroke:#155724
    style NEXT fill:#d4edda,stroke:#155724
```

Each stochastic op gets its **own** child generator derived from a single parent draw. Completion
order in the pool is non-deterministic, but no worker touches the shared generator, so the output is
identical across runs regardless of scheduling.

Five Tier-1 ops consume randomness: `iso_noise`, `motion_blur`, `random_erasing`, `color_jitter`,
`cutout`. With a thread pool, completion order is non-deterministic, so drawing from a single shared
`RandomState` inside the workers would make output depend on scheduling. The fix is a **seeded child
RNG per variant**:

```python
rng_state = self._rng.get_state()             # snapshot
child_seed_base = int(self._rng.randint(0, 2**31))

("iso_noise",      lambda f=..., s=child_seed_base+0: self._add_iso_noise(f, np.random.RandomState(s))),
("motion_blur",    lambda f=..., s=child_seed_base+1: ...),
("random_erasing", lambda f=..., s=child_seed_base+2: ...),
("color_jitter",   lambda f=..., s=child_seed_base+3: ...),
("cutout",         lambda f=..., s=child_seed_base+4: ...),

self._rng.set_state(rng_state)                # restore
self._rng.randint(0, 2**31)                   # advance by exactly one draw
```

Properties:

- **Deterministic per variant.** Variant *k* always sees seed `child_seed_base + k`, regardless of
  which thread runs it or when it finishes.
- **Deterministic per student.** `child_seed_base` is drawn from the parent RNG, which advances by
  **exactly one** value per `augment()` call — the snapshot/restore/single-draw dance guarantees the
  parent's trajectory does not depend on how many RNG-consuming ops exist. Adding a sixth random op
  will not change any earlier student's output.
- **Reproducible across runs.** The parent is seeded from `pipeline.random_seed` (**42**) via the
  orchestrator, so a re-run over the same manifest produces byte-identical variants.
- **Offsets are contiguous** (`+0` … `+4`), so distinct ops on the same student get distinct streams.

`Tier2PoseSynthesizer` takes the same `random_seed` and holds a `RandomState` for glasses selection,
though the current `_overlay_glasses` iterates deterministically over the whole library.

---

## 3. Tier-2 — pose and geometry synthesis

`pipeline/tier2_pose.py`, class `Tier2PoseSynthesizer`. Config from the `tier2:` block, again
filtered through `Tier2Config.__dataclass_fields__`. Enabled by `pipeline.enable_tier2: true`.

`augment(face, quality_flagged=False)` calls, in order:
`_mediapipe_pose_variants` -> `_roll_variants` -> `_distance_variants` -> `_illumination_variants` ->
`_sqi_variants` -> `_occlusion_variants` -> `_overlay_glasses`.

### 3.1 Config values (verified)

| Key | Value | Used by |
|---|---|---|
| `tier2.yaw_soft_deg` | `20.0` | `yaw_left_soft`, `yaw_right_soft` |
| `tier2.yaw_hard_deg` | `28.0` | `yaw_left_hard`, `yaw_right_hard` (dataclass default is `35.0`; **YAML wins at 28.0**) |
| `tier2.pitch_deg` | `15.0` | `pitch_up`, `pitch_down` |
| `tier2.roll_deg` | `10.0` | `roll_left`, `roll_right` |
| `tier2.illum_bright` | `1.35` | illumination masks |
| `tier2.illum_dark` | `0.55` | illumination masks |
| `tier2.distance_far_scale` | `0.5` | `distance_far` |
| `tier2.distance_close_scale` | `1.3` | `distance_close` |
| `tier2.glasses_library` | `"assets/glasses_library/"` | glasses overlay (3 PNGs present) |
| `tier2.occlusion_top_ratio` | `0.20` | *declared but not read* by `_occlusion_variants` |
| `tier2.occlusion_side_ratio` | `0.30` | *declared but not read* |
| `tier2.use_3ddfa` | `false` | 3DDFA path stays off |

### 3.2 MediaPipe dependency — and how it failed silently

```mermaid
flowchart TD
    INIT["Tier2PoseAugmentor init"] --> TRY["load FaceLandmarker"]
    TRY -->|ok| ON["tier2_pose ACTIVE<br/>~44.7 variants/student"]
    TRY -->|"libGLESv2.so.2 missing"| CATCH["except Exception<br/>log warning, disable stage"]
    CATCH --> OFF["tier2_pose INACTIVE<br/>~21 variants/student"]
    OFF --> OLD["BEFORE: run reports success<br/>bundle looks healthy"]
    OFF --> NEW["NOW: validate_stage_activation<br/>aborts the run"]

    style ON fill:#d4edda,stroke:#155724
    style OLD fill:#f8d7da,stroke:#721c24
    style NEW fill:#d4edda,stroke:#155724
```

The stage catches its own initialisation failure by design, so a missing system library degraded the
augmentation set by more than half while the run still exited 0. `validate_stage_activation()` now
makes that state fatal unless `--allow-degraded` is passed explicitly.

Tier-2 pose synthesis requires **MediaPipe FaceLandmarker**. The loader prefers the modern tasks API
(`mediapipe.tasks.python.vision.FaceLandmarker`) and falls back to the legacy
`mp.solutions.face_mesh`. The model file is `models/face_landmarker.task` if present, otherwise it is
downloaded to the temp directory.

> **Production incident.** In Docker, FaceLandmarker failed to load because **`libGLESv2.so.2` was
> missing**. The `except Exception` around initialisation logs a warning and sets
> `self._face_landmarker = None` — so Tier-2 **silently disabled its pose variants** and
> variants/student fell from **44.7 to ~21** while the run still reported success. Installing
> **`libgles2`** fixed it. The orchestrator now computes stage activation explicitly:
> `tier2_active = self.tier2 is not None and bool(getattr(self.tier2, "_face_landmarker", None) or
> getattr(self.tier2, "_face_mesh", None))`, and a requested-but-inactive stage aborts the run rather
> than enrolling from a fraction of the intended set. See
> [`06-quality-and-validation.md`](06-quality-and-validation.md).

Note the failure shape: **only the pose variants are gated on MediaPipe.** Roll, distance,
illumination, SQI, occlusion and glasses all run unconditionally, which is precisely why the
degradation looked survivable rather than crashing.

### 3.3 Yaw — landmark-driven homography

Four landmarks are read from the 468-point mesh (normalised coordinates x image size):

| Index | Point |
|---|---|
| `1` | nose tip |
| `33` | left eye outer corner |
| `263` | right eye outer corner |
| `152` | chin |

The shift magnitude is a sine of the requested yaw, scaled to 15% of face width:

```
shift = sin(yaw_deg * pi/180) * w * 0.15
```

with `w = 112`: at `yaw_soft = 20 deg`, `shift ~ 5.75 px`; at `yaw_hard = 28 deg`, `shift ~ 7.89 px`.

Each landmark is displaced by a **different fraction** of that shift, which is what creates apparent
perspective rather than a plain translation:

```
dx = shift * [ -1.0,  -0.5,  +0.5,  0.0 ]
               nose   l.eye  r.eye  chin
```

The nose (nearest the camera, furthest from the vertical rotation axis) moves most and *against* the
eye corners; the two eye corners move in opposite directions, compressing the far half of the face
and expanding the near half; the chin is the anchor. Then:

```
H, _ = cv2.findHomography(src_pts, dst_pts)        # 4 correspondences -> 8 DoF
warped = cv2.warpPerspective(face, H, (w, h), borderMode=cv2.BORDER_REPLICATE)
```

The homography is the projective map

```
[x' y' 1]^T ~ H * [x y 1]^T,   H = [[h11 h12 h13], [h21 h22 h23], [h31 h32 1]]
x' = (h11*x + h12*y + h13) / (h31*x + h32*y + 1)
y' = (h21*x + h22*y + h23) / (h31*x + h32*y + 1)
```

Four point pairs give exactly the 8 degrees of freedom, so `findHomography` solves rather than fits —
no outlier rejection is possible or needed. `H` is `None` only for degenerate configurations, which
the loop skips with `continue`.

`quality_flagged=True` (propagated from the quality gate) suppresses the two **hard** yaw
configurations, leaving only the +/-20 deg pair — a low-quality source is not asked to survive the
most aggressive warp.

### 3.4 Pitch

Same four landmarks, same homography machinery, vertical displacement, with a smaller scale factor:

```
vshift = sin(pitch_deg * pi/180) * h * 0.12          # ~3.48 px at 15 deg
dy = vshift * [ -0.9,  -0.4,  -0.4,  +0.9 ]
                nose   l.eye  r.eye   chin
```

Nose and chin move in opposite directions (the vertical foreshortening signature of a head tilt), eye
corners move together and less.

### 3.5 Roll — pure affine

`_roll_variants` uses the same `getRotationMatrix2D` / `warpAffine` construction as Tier-1's
`_rotate`, at `+/-roll_deg = +/-10 deg`. This is genuinely correct geometry: in-plane rotation *is* a
2D rigid transform, so unlike yaw/pitch it is not an approximation of anything. Note the deliberate
overlap with Tier-1's `rotate_left/right` at +/-15 deg — the pipeline ends up with roll coverage at
{-15, -10, +10, +15} deg.

### 3.6 Distance

```
distance_far:    112 --INTER_AREA(x0.5)--> 56x56 --GaussianBlur(3x3, sigma=0.5)--> --INTER_LINEAR--> 112
distance_close:  crop_ratio = 1/1.3 ~ 0.769 -> central 86x86 --INTER_LANCZOS4--> 112
```

`distance_far` adds the blur *at the small scale*, which is the physically right ordering — the
optical blur happens before sampling, not after upscaling. `distance_close` is a centre crop and
Lanczos upsample; because the crop is applied to the already 5-point-aligned face, the inter-ocular
geometry is preserved and the result reads as a nearer student rather than a mis-aligned one.

Both have `> 10` px sanity guards and are skipped (not errored) if the geometry degenerates.

### 3.7 Illumination gradients

`_illumination_variants` builds a full 2D multiplicative mask and applies it via
`_apply_illumination_mask`:

```
I_out(x, y, c) = clip( I(x, y, c) * M(x, y), 0, 255 )
```

with `bright = 1.35`, `dark = 0.55`:

| Variant | Mask |
|---|---|
| `illum_side_left` | `M(x, y) = linspace(1.35, 0.55, w)[x]`, tiled over rows |
| `illum_side_right` | `M(x, y) = linspace(0.55, 1.35, w)[x]` |
| `illum_top` | `M(x, y) = linspace(1.40, 0.60, h)[y]`, tiled over columns |

Note `illum_top` uses `bright + 0.05` and `dark + 0.05` — a deliberate `+0.05` offset so the top-lit
variant is not a pure transpose of the side-lit ones.

**Limitation.** As with Tier-1's `_side_window_shadow`, this is a 1-D ramp with no shading model. It
cannot cast a nose shadow, cannot produce a specular highlight, and cannot represent a point source.
It is a coarse but extremely cheap way to cover the "half the face is in shade" domain gap.

### 3.8 SQI — Self-Quotient Image

`_sqi_variants` is the *inverse* strategy: rather than adding illumination variation, it **removes**
it, producing a lighting-normalised representation.

```
Q(x, y) = I_gray(x, y) / ( (G_sigma * I_gray)(x, y) + eps ),   eps = 1e-5
```

The denominator is a Gaussian low-pass estimate of the ambient illumination field. Because
illumination is (to first order) a slowly varying multiplicative term — `I = R * L` with reflectance
`R` high-frequency and illumination `L` low-frequency — the quotient approximately cancels `L` and
leaves the reflectance structure the recognizer actually depends on.

The quotient is then min-max renormalised to 8 bits and re-expanded to 3 channels:

```
Q_norm = (Q - Q_min) / (Q_max - Q_min) * 255      (guarded by Q_max - Q_min > 1e-6)
```

Three strengths, by kernel size (`sigmaX=0`, so sigma is derived from the kernel by OpenCV's
`sigma = 0.3*((k-1)/2 - 1) + 0.8`):

| Variant | Kernel | Derived sigma | Behaviour |
|---|---|---|---|
| `sqi_mild` | `5x5` | ~1.1 | Subtle; removes only very local illumination |
| `sqi_medium` | `15x15` | ~2.9 | Classroom shadows |
| `sqi_strong` | `31x31` | ~5.3 | Harsh glare / backlight |

**Limitation.** SQI is computed on the **grayscale** image and returned as a replicated 3-channel
image, so all colour information is destroyed — an SQI variant is closer to an edge map than a
photograph. Small kernels also cancel genuine reflectance detail along with illumination (the
frequency separation between `R` and `L` is an assumption, not a fact), which is why three strengths
are emitted and the identity filter picks the survivors.

### 3.9 Occlusion synthesis

`_occlusion_variants` does **not** draw black rectangles — it draws plausible classroom accessories
with OpenCV primitives. It emits **6** variants (the class docstring's "3" is stale):

**Masks** — `mask_blue` `(230,210,170)`, `mask_white` `(240,240,240)`, `mask_black` `(30,30,30)`.
A 5-vertex polygon in normalised coordinates, `cv2.fillPoly`:

```
(0.15w, 0.55h) -> (0.85w, 0.55h) -> (0.90w, 0.90h) -> (0.50w, 1.00h) -> (0.10w, 0.90h)
```

covering the lower ~45% of the face from cheekbone to chin. Two ear-loop lines run to the image
edges, plus three horizontal pleat lines at `y = 0.65h, 0.75h, 0.85h` for the two surgical variants
only.

**Caps** — `cap_black` `(20,20,20)`, `cap_red` `(30,30,180)`, `cap_blue` `(180,50,30)` (BGR).
A dome (`cv2.ellipse`, angles 180->360, axes `0.45w x 0.25h`, centre `(0.5w, 0.25h)`) plus a brim
(angles 0->180, axes `0.45w x 0.10h`), then a brim shadow composited at 30% via
`cv2.addWeighted(overlay, 0.3, img, 0.7, 0, img)`.

**Limitation.** Flat-colour polygons with no texture, no cloth folds beyond three straight lines, no
shading that follows face curvature, and fixed geometry independent of the actual landmarks. The mask
variants are the strongest test of the identity filter in the whole pipeline — they hide the mouth
and jawline entirely, and their acceptance depends on the recognizer's periocular robustness.

### 3.10 Glasses overlay

`_load_glasses_library` loads `*.png` from `assets/glasses_library/` with `cv2.IMREAD_UNCHANGED`,
keeping only true **BGRA** (`ndim == 3 and shape[2] == 4`) images and warning on the rest. Three are
shipped: `glasses_01_round_black.png`, `glasses_02_rect_brown.png`, `glasses_03_aviator_gold.png` —
so three variants, named `glasses_overlay_1..3`.

Placement and compositing:

```
target_w = 0.85*w = 95 px,  scale = target_w / glasses.shape[1],  INTER_AREA
y_start  = 0.28*h = 31 px,  x_start = (w - gw) // 2
blended  = alpha*BGR_glasses + (1 - alpha)*ROI_face,   alpha = A/255
```

Standard "over" alpha compositing on the eye-region ROI. A bounds check (`y_start + gh > h`, etc.)
skips any overlay that would not fit rather than clipping it.

**Limitation.** Fixed placement at 28% height and 85% width — it is *not* landmark-aligned, so on a
face whose eye line sits off the canonical position the frames land high or low. There is no lens
refraction, no reflection, no shadow on the cheek, and no perspective match to a yawed face (glasses
are only composited onto the frontal crop).

---

## 4. The 3D-vs-2D limitation, and `tier2_3ddfa`

```mermaid
flowchart TB
    subgraph TWO["2D homography — what ships"]
        A1["Source frontal pixels"] --> A2["Landmark-driven warp"]
        A2 --> A3["Visible side stretched"]
        A3 --> A4["Both eyes still visible<br/>geometrically impossible"]
        A3 --> A5["Occluded cheek/ear<br/>never revealed"]
    end

    subgraph THREE["3DMM re-render — tier2_3ddfa, not enabled"]
        B1["Fit 3D morphable model"] --> B2["Rotate mesh in 3D"]
        B2 --> B3["Re-render with<br/>correct self-occlusion"]
        B3 --> B4["Far eye occludes<br/>as it physically would"]
    end

    TWO -.->|"acceptable to ~28 deg yaw"| USE["yaw_soft 20, yaw_hard 28"]
    THREE -.->|"needed beyond that"| USE

    style A4 fill:#f8d7da,stroke:#721c24
    style A5 fill:#f8d7da,stroke:#721c24
    style B4 fill:#d4edda,stroke:#155724
```

This is why `yaw_hard_deg` is capped at **28 deg** in config rather than the dataclass default of 35:
past roughly that angle the 2D approximation stops producing a plausible face, and every variant it
makes is then discarded by the identity filter anyway.

Everything in §3.3–3.4 is a **2D approximation of an out-of-plane rotation**. A homography is exact
only for a **planar** surface (or for pure camera rotation about the optical centre). A face is
neither. Consequently the 2D yaw warp:

- **cannot reveal occluded geometry.** Turning a head 30 deg exposes cheek and ear that were not in
  the source image. A warp can only rearrange pixels it already has, so it stretches the visible side
  instead of revealing the hidden one.
- **cannot model self-occlusion.** At real yaw the nose begins to occlude the far eye. The warp keeps
  both eyes fully visible, producing a face that is geometrically impossible.
- **distorts depth-varying features non-physically.** The nose, being the highest-relief feature,
  suffers most: the `-1.0` shift coefficient smears it rather than rotating it.
- **degrades with angle.** The module's own analysis is explicit that 2D homography warps "produce
  unrealistic artifacts at yaw angles beyond +/-35 deg". This is why the deployed
  `tier2.yaw_hard_deg` is **28.0**, well inside that limit, rather than the dataclass default of 35.0.

`pipeline/tier2_3ddfa.py` (`Tier2ExtremePoseSynthesizer`, 521 lines) exists to cover the range where
the 2D warp breaks down. It:

- fits a 3D face model (full **3DDFA_V2** 3DMM per Guo et al., ECCV 2020, when installed; otherwise a
  self-contained fallback that solves **PnP** against a canonical 3D landmark set built from
  MediaPipe landmarks);
- recovers pose as a Rodrigues rotation vector, converts to a matrix, and extracts current Euler
  angles:
  ```
  yaw   = atan2(R[1,0], R[0,0])
  pitch = atan2(-R[2,0], sqrt(R[2,1]^2 + R[2,2]^2))
  ```
- builds the **delta** rotation to the target and composes it,
  `R_new = (R_yaw * R_pitch) * R_current`, with the standard basis matrices
  ```
  R_yaw   = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]      (about Y)
  R_pitch = [[1, 0, 0], [0, cp, -sp], [0, sp, cp]]      (about X)
  ```
- re-projects the canonical 3D vertices with `cv2.projectPoints` under `R_new` and warps the texture
  to the new projected landmarks.

Its `ExtremePoseConfig` defaults are `yaw_angles = [-60, -45, +45, +60]` and
`pitch_angles = [-25, +25]`, producing `yaw_extreme_left_45`, `yaw_extreme_right_60` and friends —
exactly the hard-yaw band the 2D warp cannot serve. Because 3D re-projection handles self-occlusion
naturally, a rendered 60 deg face is geometrically valid in a way a homography-warped one is not.

**It is not enabled.** `tier2.use_3ddfa: false`. The orchestrator only imports
`Tier2ExtremePoseSynthesizer` when that flag is true, and logs a warning (leaving
`self._tier2_3ddfa = None`) if the import or model load fails. Turning it on requires the 3DDFA_V2
model files under `models/3ddfa/` and `torch`.

**Caveat on the fallback path.** Even with `use_3ddfa: true`, if the real 3DDFA_V2 package is absent,
the fallback's final step is `cv2.getAffineTransform` on **three** landmark pairs — a 6-DoF affine
map, which is a *weaker* transform than the homography Tier-2 already uses. The 3D reasoning happens
in computing the *targets*; the texture transfer itself is still a 2D warp. The full 3DMM re-render
is what delivers the advertised benefit, and that requires the actual dependency.

---

## 5. What augmentation guarantees, and what it does not

**Guarantees.**

- Deterministic output for a fixed `pipeline.random_seed` (42) and a fixed input crop.
- Shape and dtype invariance: every variant is `(112, 112, 3)` `uint8`, shape-checked before it
  enters `all_candidates`.
- Declared count equals emitted count for Tier-1 — enforced by `_OP_NAMES` plus a test.
- Loud failure: per-variant exceptions log at `WARNING`; a requested-but-inactive tier aborts the run.

**Does not guarantee.**

- That a variant preserves identity. That is the identity filter's job, at threshold **0.48**.
  Measured: **98.6%** of candidates survive, **44.7** accepted per student across **337** students.
- That the *same* variants are accepted for every student. A student whose portrait is already dim
  loses `brightness_down` and gains nothing from `histogram_stretch`; masks and cutout are the usual
  casualties.
- Physical correctness. Every transform in this document is a cheap proxy for an optical or geometric
  process, and each section above names where its proxy breaks.

Downstream, the accepted set is embedded, weighted (`aggregation.weight_mode: source_sim`, anchored
to the source embedding), and clustered into `sub_center.k = 3` spherical sub-centres before entering
the HNSW index — see [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md).
