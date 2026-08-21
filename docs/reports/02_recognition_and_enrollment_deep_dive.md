# Architectural Report 02: Face Recognition & Enrollment Pipeline Analysis

This report provides a detailed technical analysis of the biometric enrollment and recognition pipelines. It focuses on solving the Single Sample Per Person (SSPP) problem, comparing synthetic 3D rendering with guided video ingestion, and evaluating state-of-the-art recognition backbones.

---

## 1. The Single Sample Per Person (SSPP) Challenge

In traditional face recognition systems, enrolling a user with a single static photo results in a template that lacks variation in pose, facial expression, and lighting. This leads to high **False Rejection Rates (FRR)** when the user is captured at different angles or under varying illumination at runtime.

### Strategic Mitigation Options
To resolve this, the system must expand a single enrollment into a robust gallery template. Two approaches are compared below:

```
SSPP Mitigation Paths:
─────────────────────────────────────────────────────────────────────────────
Option A: Synthetic Augmentation (Target V0)
  [1 Photo] ──► [3D Mesh Normals] ──► [Homography Warp] ──► [SH Relighting] ──► [Embeddings]

Option B: Guided Video Capture (Target V1 - Recommended)
  [3-5s MP4] ──► [Quality Scoring] ──► [Real Frame Selection] ───────────────► [Embeddings]
─────────────────────────────────────────────────────────────────────────────
```

---

## 2. In-Depth Comparison: Synthetic 3D vs. Guided Video Ingestion

### Synthetic Augmentation Pipeline (Target V0)
This approach attempts to computationally model pose and lighting variations from a single input photo:
* **3D Geometry Pose Warp:** Uses MediaPipe Face Mesh to extract 3D coordinates. It projects the 2D photo onto a 3D head model and warps the texture using homography matrices to simulate yaw (left/right turn) and pitch (up/down).
* **Spherical-Harmonics (SH) Relighting:** Estimates per-vertex surface normals and applies Basri-Jacobs Spherical Harmonics coefficients to synthesize light source displacement (e.g. overhead or side lighting).

#### Technical Limitations
1. **Texture Stretching & Occlusion:** Homography warping cannot synthesize hidden facial regions (e.g. behind the nose or ears). Rotating the face past ±10 degrees results in severe visual stretching artifacts.
2. **Computational Overhead:** Executing 3D mesh projection, texture mapping, and real-time SH lighting rendering per student is highly GPU-intensive.
3. **Artifact-Induced Noise:** Biometric models are highly sensitive to pixel-level anomalies. Synthetic artifacts are often interpreted by deep neural networks as features, degrading recognition accuracy.

### Guided Video Ingestion Pipeline (Target V1)
Instead of mathematically simulating variations, the system captures them directly:
* **Interactive UI:** The enrollment interface guides the user to perform a 3–5 second slow head turn (yaw: left to right, pitch: slight tilt up/down).
* **Quality-Driven Frame Selection:** The pipeline streams the video frames cloud-side and runs real-time filtering:
  1. **SCRFD Detector:** Bounding box size and keypoint verification.
  2. **Laplacian Blur:** Rejects frames with motion blur.
  3. **3D MediaPipe Yaw/Pitch Guardrail:** Discards overlapping or redundant angles, ensuring the final set includes:
     * One frontal shot (yaw $\approx 0^\circ$).
     * Two left-yaw shots ($15^\circ$, $30^\circ$).
     * Two right-yaw shots ($15^\circ$, $30^\circ$).
     * High-exposure and low-exposure variations.
* **Liveness Proof:** Natural micro-motions (eyeblink, skin elasticity changes) provide immediate liveness validation, making static print or screen-replay spoofing attacks structurally impossible.

#### Algorithmic Comparison
| Metric / Feature | Synthetic 3D Augmentation (V0) | Guided Video Ingestion (V1) |
| :--- | :--- | :--- |
| **Data Authenticity** | Simulated (contains mathematical approximations). | 100% Authentic Biometric Data. |
| **Yaw Limits** | Restricted to $\pm 10^\circ$ before warping breaks. | Captures full natural range ($\pm 45^\circ$). |
| **Lighting Realism** | Approximated via SH shading. | True physical sensor response. |
| **Liveness Integration** | Separate step required (e.g. MiniFASNet). | Inherent temporal liveness (micro-movements). |
| **Code Maintainability** | High complexity (OpenGL/Shader code). | Low complexity (Filtering & Frame selection). |

---

## 3. Analysis of Recognition Ensemble Backbones

The SmartClass recognition engine uses an ensemble of multiple deep learning models to generate robust consensus decisions, minimizing single-model bias.

```
Ensemble Consensus Graph:
┌─────────────────┐     ┌────────────────┐
│   Aligned Crop  ├────▶│ AdaFace (CNN)  ├─────┐
└────────┬────────┘     └────────────────┘     │
         │              ┌────────────────┐     │
         ├─────────────▶│ ArcFace (CNN)  ├─────┼──▶ [Weighted Consensus Engine]
         │              └────────────────┘     │
         │              ┌────────────────┐     │
         ├─────────────▶│ MobFace (ONNX) ├─────┤
         │              └────────────────┘     │
         │              ┌────────────────┐     │
         └─────────────▶│ LVFace (ViT)   ├─────┘
                        └────────────────┘
```

### 1. Current Models (Retained)
* **AdaFace (CNN):** Employs an image-quality-adaptive loss function. It automatically assigns low weights to low-quality/blurry crops, making it resilient to surveillance-style classroom footage.
* **ArcFace (CNN):** The industry standard for angular margin loss. It maximizes geodesic distance on the hypersphere, providing strong inter-class discrimination.
* **MobileFaceNet (ONNX):** Lightweight, extremely fast CNN model. Highly optimized for speed, it acts as the baseline voter in the ensemble.

### 2. Version 0 Upgrade: MagFace
MagFace introduces a quality-aware adaptive margin where the magnitude of the embedding vector represents the quality of the face crop.
* *Advantage:* Naturally clusters high-quality images closer to the class center while pushing low-quality images to the boundaries.
* *Drawback:* Relies on CNN backbones that are increasingly outpaced by Vision Transformer (ViT) architectures.

### 3. Version 1 Upgrade: ViT-based LVFace (Recommended)
LVFace utilizes a Vision Transformer (ViT) backbone coupled with Localized Relation Modeling.
* *Advantage:* Unlike CNNs, which process pixels locally, ViTs capture global dependencies across the entire face (e.g. relationship between eye shape and jawline).
* *Performance:* LVFace achieves significantly higher Verification Accuracy (TAR@FAR) on benchmarks like IJB-C compared to MagFace, especially under partial occlusions (e.g. hands on faces, eyeglasses).

---

## 4. Preprocessing and Quality Gates

Both target architectures maintain a rigorous multi-stage guardrail system during ingestion to prevent garbage-in, garbage-out data corruption:

```
Ingestion Guardrail Pipeline:
[Raw Image/Frame]
      │
      ▼
┌───────────────┐
│     SCRFD     │ ──(No face detected)──▶ [Hard Reject / Discard]
└──────┬────────┘
       │ (Success)
       ▼
┌───────────────┐
│     CLAHE     │ ──(Under/Overexposure)──▶ [Adaptive Histogram Equalization]
└──────┬────────┘
       │
       ▼
┌───────────────┐
│   MediaPipe   │ ──(Yaw/Pitch > Threshold or Occluded)──▶ [Hard Reject]
└──────┬────────┘
       │ (Success)
       ▼
┌───────────────┐
│  MiniFASNet   │ ──(Liveness Score < 0.85)──▶ [Route to Manual Review Queue]
└──────┬────────┘
       │ (Valid Liveness)
       ▼
[Biometric Extraction Engine]
```

1. **SCRFD (Sample-Driven Face Detector):** Exceeds classical RetinaFace in efficiency. Warms up ONNX sessions to ensure sub-10ms bounding box and 5-point landmark localization.
2. **CLAHE (Contrast Limited Adaptive Histogram Equalization):** Prevents local noise amplification while normalizing extreme illumination gradients across the face.
3. **MediaPipe Landmark Check:** Validates 478 landmarks to enforce rigid geometrical thresholds. Rejects frames with blink-occlusions or head turns exceeding limits.
4. **MiniFASNet (Presentation Attack Detection):** A dual-branch network analyzing texture depth and structural frequencies. It detects paper prints, screen replays, and silicone masks, routing suspicious enrollments to the **Manual Review Queue**.

---

## 5. Architectural Recommendation

To achieve maximum accuracy and operational reliability, the system should adopt the **Target V1 Enrollment Pipeline**:
1. **Deprecate the synthetic augmentation module** to avoid processing artifacts and maintain clean, biological training data.
2. **Implement Guided Video Ingestion** to natively collect natural yaw, pitch, and lighting variations.
3. **Integrate ViT-based LVFace** into the ensemble to harness global semantic feature modeling, complementing the CNN structures of ArcFace and AdaFace.
