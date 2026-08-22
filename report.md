I checked the report itself and then verified the CodeFormer ecosystem against PyPI and the upstream repositories. There is an important correction to make.

### 1. The statement in your report is technically too broad

Your report currently says:

> “`codeformer-pytorch` does not exist on PyPI” and later “No installable CodeFormer arch package exists (§5). Requires vendoring.”  

The first part is correct **for that exact package name**: I could not verify a PyPI package called `codeformer-pytorch`.

But the second statement is **not correct as written**.

There are in fact installable PyPI packages:

* `codeformer` — PyPI package, latest release 0.0.11 from March 20, 2023. ([PyPI][1])
* `codeformer-pip` — PyTorch implementation, version 0.0.4, installable using `pip install codeformer-pip`. ([PyPI][2])
* `vscodeformer` — another CodeFormer implementation/integration, also published on PyPI. ([PyPI][3])

So:

**“No CodeFormer package exists” = false.**

### 2. But your underlying dependency problem is still real

This is the important distinction.

`codeformer-pip` exists, but it is **not a modern, maintained drop-in dependency for your current SmartClass stack**.

Its latest PyPI release is from **March 23, 2023**, and PyPI only advertises Python 3.7–3.9 classifiers. ([PyPI][2])

Its GitHub repository is tiny and has only nine commits; it essentially packages CodeFormer rather than providing a modern compatibility layer. ([GitHub][4])

More importantly, the package contains the actual CodeFormer architecture source. Its `codeformer_arch.py` defines the `CodeFormer` network and imports its own bundled `vqgan_arch` and registry modules. ([GitHub][5])

So the situation is better described as:

> **A packaged CodeFormer implementation exists, but there is no trustworthy, current, drop-in CodeFormer architecture dependency compatible with the project's current PyTorch/torchvision stack.**

That is a much more defensible engineering statement.

### 3. Why your current `requirements.txt` approach is still broken

Your report says the existing plan was:

```text
pip install codeformer-pytorch basicsr facexlib
```

and that `codeformer-pytorch` could not be installed. 

That part is a valid finding.

The upstream CodeFormer repository itself does **not** present CodeFormer as a normal PyPI architecture dependency. Its documented installation is repository-based: clone CodeFormer, install its requirements, and use the repository's BasicSR-based code. 

The architecture itself lives inside the repository under:

```text
basicsr/
└── archs/
    └── codeformer_arch.py
```

and it depends on the repository's VQGAN implementation and BasicSR registry. ([GitHub][6])

The upstream inference stack also depends on CodeFormer-specific `facelib` and restoration helpers. ([GitHub][7])

So **upstream CodeFormer is fundamentally a repository/framework integration**, not a clean single-package dependency.

### 4. Your BasicSR concern is also legitimate

Your report says:

> `basicsr==1.4.2` imports `torchvision.transforms.functional_tensor`, which was removed in torchvision 0.17. 

This is a real compatibility problem in the old CodeFormer/BasicSR ecosystem.

The upstream CodeFormer code itself contains imports such as:

```python
from torchvision.transforms.functional import normalize
```

in some paths, but the broader CodeFormer/BasicSR ecosystem and historical dependencies have accumulated compatibility problems with newer torchvision versions. ([GitHub][7])

There are also longstanding upstream issues showing that simply mixing current BasicSR with the old CodeFormer code can produce import incompatibilities. ([GitHub][8])

So your report is right about the **engineering risk**, even though the sentence “no installable package exists” is not precise enough.

---

# 5. What this means specifically for SmartClass

Your system currently has:

```text
PyTorch 2.4.1 + CUDA 12.1
RTX 4050 6 GB
ONNX Runtime GPU
ResNet-50 embedding model
```

and CodeFormer is currently disabled because of the dependency issue. 

Your report also says the pretrained:

```text
models/codeformer.pth
```

is already present and is approximately 376 MB. 

That changes the recommendation considerably.

### I would NOT install `codeformer-pip` directly into your main environment.

That would introduce an old 2023 package into your modern vision stack and potentially create exactly the dependency conflicts you're trying to eliminate.

Instead, there are three choices:

| Approach                              | Technical quality | Recommendation                 |
| ------------------------------------- | ----------------: | ------------------------------ |
| `pip install codeformer-pytorch`      |   ❌ Doesn't exist | Reject                         |
| `pip install codeformer-pip`          | ⚠️ Exists but old | Not recommended for main stack |
| Vendor/adapt CodeFormer architecture  |      ✅ Controlled | **Best for your project**      |
| Isolated CodeFormer service/container | ✅ Very controlled | **Possibly even better**       |

### 6. What “vendoring” should mean in your project

You do **not** need to copy the whole CodeFormer repository blindly.

For your use case, the useful architecture path is roughly:

```text
CodeFormer
   │
   ├── CodeFormer architecture
   │      └── codeformer_arch.py
   │
   ├── VQGAN architecture
   │      └── vqgan_arch.py
   │
   ├── required BasicSR utilities/registry
   │
   └── pretrained weights
          └── codeformer.pth
```

The actual CodeFormer architecture is relatively self-contained conceptually, although the upstream implementation relies on BasicSR's architecture registry and VQGAN components. ([GitHub][6])

That means your best engineering approach is:

```text
smartclass/
├── smartclass_enrollment_augmentation/
│
├── third_party/
│   └── codeformer/
│       ├── codeformer_arch.py
│       ├── vqgan_arch.py
│       ├── registry.py
│       └── minimal_utils/
│
├── models/
│   └── codeformer.pth
│
└── restoration/
    └── codeformer_adapter.py
```

Then your application owns the integration.

### 7. Even better: isolate restoration from enrollment

This is the architecture I would prefer for your system:

```text
                  SMARTCLASS EAP
                        │
                        ▼
                Face Detection
                        │
                        ▼
                Quality Gate
                        │
             ┌──────────┴──────────┐
             │                     │
       Good-quality face     Poor-quality face
             │                     │
             ▼                     ▼
        Recognition          Restoration
             │                     │
             │                CodeFormer
             │                     │
             │                     ▼
             │               Re-run quality
             │                     │
             └──────────┬──────────┘
                        ▼
                   Recognition
                        │
                        ▼
                  FAISS Matching
```

But there is a **critical caveat**.

CodeFormer does not magically recover information that was never captured.

Your own evaluation found:

* 90% of detected classroom faces are below 60 px.
* `<40 px`: 0% reached cosine ≥ 0.48.
* `40–60 px`: only 6.9%.
* `60–80 px`: 63.3%.
* `>120 px`: 100%. 

Therefore:

**CodeFormer should be treated as a secondary enhancement stage, not the primary solution to the classroom problem.**

Your report correctly identifies camera geometry/resolution as the dominant issue. 

---

# 8. There is an even bigger problem with using CodeFormer here

This is the part I would add to your report.

CodeFormer is primarily a **face restoration / perceptual reconstruction** model.

Your recognition pipeline needs **identity preservation**.

Those goals are not identical.

A restoration model can produce a visually cleaner face while potentially introducing or hallucinating details. In an attendance system, that is dangerous because:

```text
better-looking face
        ≠
more trustworthy identity embedding
```

For your system, the correct evaluation isn't:

> “Does the restored face look better?”

It is:

> **“Does restoration increase genuine-match similarity without increasing false matches?”**

That means you need an experiment like:

```text
Original classroom crop
        │
        ├──> ArcFace embedding ──> similarity
        │
        └──> CodeFormer
                 │
                 ▼
          restored crop
                 │
                 ▼
          ArcFace embedding
                 │
                 ▼
              similarity
```

Then measure:

```text
Δcosine = restored_similarity - original_similarity
```

and, critically:

```text
FAR
FRR
ROC / DET
identity-consistency
```

Don't enable CodeFormer just because its output looks sharper.

---

# 9. I would change §5 of your report

Your current wording:

> “`codeformer-pytorch` does not exist on PyPI...”
> “No installable CodeFormer arch package exists...” 

should become something closer to:

> **CodeFormer dependency compatibility remains unresolved.** The documented `codeformer-pytorch` package is not available on PyPI, so the existing installation path cannot work. Separate packages such as `codeformer-pip` do exist, but their latest releases date from March 2023 and they are not a validated drop-in dependency for the project's current PyTorch/torchvision stack. Upstream CodeFormer is repository-based and couples the architecture to its BasicSR/VQGAN/facelib code. Because the project already contains the pretrained `codeformer.pth` checkpoint, the preferred integration is to vendor the minimal required CodeFormer architecture and dependencies, or isolate CodeFormer in a separate container, then validate identity preservation before enabling restoration.

That is much more technically accurate.

---

# 10. One more important correction: “requires vendoring”

I would change:

> **Requires vendoring**

to:

> **Recommended: vendor minimal architecture or isolate as a separate service**

because vendoring is **not literally the only possible solution**.

You have at least:

```text
Option A
Minimal vendored architecture
        ↓
Best integration with SmartClass
```

or

```text
Option B
Separate CodeFormer container/service
        ↓
Old dependencies isolated
        ↓
Main SmartClass environment remains clean
```

For your Docker architecture, **Option B is particularly attractive** because you already have a multi-service architecture.

Something like:

```text
edge-api
   │
   └──── HTTP/gRPC ────> restoration-service
                              │
                              ▼
                         CodeFormer
                         isolated env
```

This prevents CodeFormer's legacy dependency tree from contaminating:

```text
edge-api
hub
enrollment
monitoring
FAISS
ONNX Runtime
```

---

# Final verdict

Your report's **engineering conclusion is mostly right, but the CodeFormer wording needs correction**.

**Verified:**

* `codeformer-pytorch` is not a usable PyPI dependency.
* `codeformer` and `codeformer-pip` packages do exist. ([PyPI][1])
* `codeformer-pip` is very old, last released March 23, 2023. ([PyPI][2])
* Upstream CodeFormer is tightly coupled to its BasicSR/VQGAN/facelib repository structure. ([GitHub][9])
* Therefore, **there is no good evidence that simply adding a modern `pip install ...` dependency is a safe solution for your current SmartClass stack**.
* Your pretrained `codeformer.pth` means you don't need to obtain a new model checkpoint. 
* **The classroom resolution problem remains much more important than CodeFormer**, based on your 342-face evaluation. 

My recommendation for SmartClass is:

**Do not replace your main environment with `codeformer-pip`. Either vendor a minimal, pinned CodeFormer implementation or isolate CodeFormer into its own restoration container, and only enable it after an identity-preservation/FAR evaluation.**

Your P0 camera fix should remain ahead of CodeFormer in priority. 

[1]: https://pypi.org/project/codeformer/0.0.11/?utm_source=chatgpt.com "codeformer · PyPI"
[2]: https://pypi.org/project/codeformer-pip/ "codeformer-pip · PyPI"
[3]: https://pypi.org/project/vscodeformer/?utm_source=chatgpt.com "vscodeformer · PyPI"
[4]: https://github.com/kadirnar/codeformer-pip "GitHub - kadirnar/codeformer-pip: Towards Robust Blind Face Restoration with Codebook Lookup Transformer · GitHub"
[5]: https://raw.githubusercontent.com/kadirnar/codeformer-pip/main/codeformer/basicsr/archs/codeformer_arch.py "raw.githubusercontent.com"
[6]: https://github.com/sczhou/CodeFormer/blob/master/basicsr/archs/codeformer_arch.py?utm_source=chatgpt.com "CodeFormer/basicsr/archs/codeformer_arch.py at master · sczhou/CodeFormer · GitHub"
[7]: https://github.com/sczhou/CodeFormer/blob/master/facelib/utils/face_restoration_helper.py?utm_source=chatgpt.com "CodeFormer/facelib/utils/face_restoration_helper.py at master · sczhou/CodeFormer · GitHub"
[8]: https://github.com/sczhou/CodeFormer/issues/177?utm_source=chatgpt.com "Unable to start · Issue #177 · sczhou/CodeFormer · GitHub"
[9]: https://github.com/sczhou/codeformer "GitHub - sczhou/CodeFormer: [NeurIPS 2022] Towards Robust Blind Face Restoration with Codebook Lookup Transformer · GitHub"


Yes. I checked several **actual face-restoration alternatives** to CodeFormer. For your SmartClass system, there are better choices depending on whether your priority is **easy integration, speed, or identity preservation**.

### Best alternatives for your project

| Model                | Purpose                        | Integration | Identity fidelity | Speed/compute | My verdict                                   |
| -------------------- | ------------------------------ | ----------- | ----------------- | ------------- | -------------------------------------------- |
| **GFPGAN**           | Face restoration               | 🟢 Easier   | 🟢 Good           | 🟢 Good       | **Best first alternative**                   |
| **VQFR**             | Blind face restoration         | 🟡 Moderate | 🟢 Very good      | 🟡 Moderate   | **Best research alternative**                |
| **GPEN**             | Face restoration + enhancement | 🟡 Moderate | 🟡 Good           | 🟡 Moderate   | Good                                         |
| **Real-ESRGAN**      | General super-resolution       | 🟢 Easy     | 🟡 Depends        | 🟢 Good       | **Very useful before/with face restoration** |
| **SwinIR**           | Super-resolution/restoration   | 🟡 Moderate | 🟡 Depends        | 🟡            | Useful but not face-specific                 |
| **RestoreFormer/V2** | Face restoration               | 🟡          | 🟢 Good           | 🟡            | Worth benchmarking                           |

### 1. GFPGAN — my first choice

GFPGAN is specifically designed for **real-world blind face restoration** and has a relatively straightforward inference pipeline. The official repository provides a clean version that does not require custom CUDA extensions, which is a significant advantage for your Docker environment. ([GitHub][1])

Its official installation still uses BasicSR and facexlib:

```text
GFPGAN
   ↓
BasicSR
   ↓
facexlib
```

rather than requiring you to vendor the entire architecture. ([GitHub][1])

It also has pretrained models such as GFPGANv1.3 available from the project. ([GitHub][1])

**For your project:**

```text
camera crop
    ↓
quality check
    ↓
GFPGAN
    ↓
ArcFace / MobileFaceNet
    ↓
FAISS
```

This is probably the **least painful replacement for CodeFormer**.

---

### 2. VQFR — technically very interesting

VQFR is another blind face restoration approach using a vector-quantized dictionary and parallel decoder. The project explicitly reports an emphasis on balancing **realistic facial detail and fidelity**, which is interesting for your attendance use case. ([GitHub][2])

The official repository provides pretrained VQFR models and inference code. ([GitHub][3])

However, installation is more involved:

```text
VQFR
 ├── BasicSR
 ├── facexlib
 ├── custom VQFR extension
 └── pretrained model
```

The repository explicitly instructs users to run:

```text
VQFR_EXT=True python setup.py develop
```

so it is **not as clean operationally** as GFPGAN. ([GitHub][2])

For research benchmarking, though, I would absolutely include it.

---

### 3. GPEN

GPEN is another blind face restoration architecture. The official repository supports face enhancement and provides pretrained BFR models. It also supports SR integration and even provides a ModelScope pipeline, which makes experimentation easier. ([GitHub][4])

It has an important practical advantage for you:

```text
GPEN
 ├── face restoration
 ├── super-resolution
 └── optional SR model
```

So it can be interesting for your classroom scenario.

But there is a catch: the project is older, and some of the strongest GPEN weights have licensing/commercial restrictions noted by the project itself. ([GitHub][4])

For a hackathon/prototype it is worth testing; for production I'd inspect the exact model/license before adopting it.

---

### 4. Real-ESRGAN — don't overlook this

This one isn't a direct CodeFormer replacement.

Real-ESRGAN is a **general image restoration/super-resolution** method rather than a face-identity restoration network. BasicSR itself identifies Real-ESRGAN as a practical general image restoration project, while GFPGAN is the face-restoration project. ([GitHub][5])

For your use case, this could actually be more useful than a pure face-restoration model:

```text
Tiny classroom face
        ↓
Real-ESRGAN
        ↓
better-resolution crop
        ↓
face restoration
        ↓
recognition
```

But again:

**Upscaling ≠ recovering identity information.**

A 35-pixel face cannot suddenly contain the same identity information as a native 150-pixel face just because it becomes 112×112 or 224×224.

Your own evaluation proves this: the major recognition failure is associated with the original face pixel size. 

---

## What I would actually build

I would **not** choose a single model immediately.

Build a benchmark:

```text
                 Classroom Crop
                       │
          ┌────────────┼────────────┐
          │            │            │
       Original     GFPGAN       VQFR
          │            │            │
          │         restored     restored
          │            │            │
          └────────────┼────────────┘
                       ▼
                 Same Recognizer
                       │
                       ▼
                    FAISS
                       │
             ┌─────────┴─────────┐
             ▼                   ▼
          cosine               FAR/FRR
```

Then measure, for every face-size bucket:

```text
<40 px
40–60 px
60–80 px
80–120 px
>120 px
```

You already have exactly those buckets in your evaluator. 

Measure:

```text
Original cosine
GFPGAN cosine
VQFR cosine
GPEN cosine
Real-ESRGAN + recognizer cosine
```

and don't stop there.

Also calculate:

```text
False Accept Rate
False Reject Rate
Rank-1 accuracy
ROC-AUC
identity consistency
```

That will tell you whether restoration actually improves **attendance recognition**, rather than merely producing prettier images.

---

# My ranking for SmartClass

### 🥇 GFPGAN

Best combination of **practicality + face-specific restoration + relatively straightforward deployment**. The official project has a clean inference version without custom CUDA extensions. ([GitHub][1])

### 🥈 VQFR

Best alternative when you want a stronger **research-grade restoration comparison** and are willing to handle a more complicated dependency/build process. ([GitHub][2])

### 🥉 GPEN

Good candidate when you want **restoration + SR**, but check the exact model licensing before production use. ([GitHub][4])

### 4️⃣ Real-ESRGAN

Use as a **super-resolution component**, not as a CodeFormer-equivalent identity-restoration model. ([GitHub][5])

---

## One important recommendation

Given your **RTX 4050 6 GB**, your existing ONNX/FAISS pipeline, and the fact that your biggest problem is that **90% of classroom faces are <60 px**, I would actually test this pipeline first:

```text
Camera
  ↓
Face detection
  ↓
Face-size gate
  ↓
Real-ESRGAN / lightweight SR
  ↓
GFPGAN
  ↓
ArcFace/ResNet-50
  ↓
FAISS
  ↓
identity threshold
```

But keep the restoration **behind a feature flag** until you prove that it increases genuine-match cosine without increasing false accepts.

And I would **not remove CodeFormer completely yet**. Keep it as the benchmark baseline because it is still the model you originally selected; the official repository was still being updated as recently as November 2025. ([GitHub][6])

**For your SmartClass project, GFPGAN is the first alternative I would implement and benchmark.**

[1]: https://github.com/TencentARC/GFPGAN/blob/master/README.md?plain=1&utm_source=chatgpt.com "GFPGAN/README.md at master · TencentARC/GFPGAN · GitHub"
[2]: https://github.com/TencentARC/VQFR?utm_source=chatgpt.com "GitHub - TencentARC/VQFR: ECCV 2022, Oral, VQFR: Blind Face Restoration with Vector-Quantized Dictionary and Parallel Decoder · GitHub"
[3]: https://github.com/TencentARC/VQFR/blob/main/README.md?utm_source=chatgpt.com "VQFR/README.md at main · TencentARC/VQFR · GitHub"
[4]: https://github.com/yangxy/GPEN?utm_source=chatgpt.com "GitHub - yangxy/GPEN · GitHub"
[5]: https://github.com/XPixelGroup/BasicSR?utm_source=chatgpt.com "GitHub - XPixelGroup/BasicSR: Open Source Image and Video Restoration Toolbox for Super-resolution, Denoise, Deblurring, etc. Currently, it includes EDSR, RCAN, SRResNet, SRGAN, ESRGAN, EDVR, BasicVSR, SwinIR, ECBSR, etc. Also support StyleGAN2, DFDNet. · GitHub"
[6]: https://github.com/topics/face-restoration?utm_source=chatgpt.com "face-restoration · GitHub Topics · GitHub"
