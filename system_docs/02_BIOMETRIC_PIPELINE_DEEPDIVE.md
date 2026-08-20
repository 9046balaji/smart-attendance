# Technical Design Document: Biometric Processing & Augmentation Pipeline

## 1. Stage 1: Detection, Landmark Alignment & Anti-Spoofing Guardrail

```mermaid
flowchart TD
    RAW_IMG["Raw Student Image Ingest\n(JPEG / PNG / WebP)"] --> SCRFD_DET["SCRFD 10G ONNX Detector\n(Dynamic Pyramidal Feature Extraction)"]
    SCRFD_DET --> BBOX_CHECK{"Bounding Box Detected?\n(Score ≥ 0.65)"}

    BBOX_CHECK -- No --> DLQ_NO_FACE["Dead Letter Queue (DLQ)\nLog: NO_FACE_DETECTED"]
    BBOX_CHECK -- Yes --> LANDMARKS["Extract 5 Facial Landmarks\n(Left Eye, Right Eye, Nose Tip, Mouth Left, Mouth Right)"]

    LANDMARKS --> AFFINE_TRANSFORM["Compute 2D Affine Similarity Matrix M\nMap Landmarks to Standard 112x112 Template"]
    AFFINE_TRANSFORM --> CROP_CHIP["Bilinear Interpolation Crop\nStandard Face Chip (112 x 112 x 3 RGB)"]

    CROP_CHIP --> ANTISPOOF_ENGINE["MiniFASNet Anti-Spoofing Classifier\n(2D Paper Print & Screen Replay Detection)"]
    ANTISPOOF_ENGINE --> SPOOF_CHECK{"Liveness Score S_live ≥ 0.85?"}

    SPOOF_CHECK -- No --> DLQ_SPOOF["Dead Letter Queue (DLQ)\nLog: SPOOF_ATTACK_CLASSIFIED"]
    SPOOF_CHECK -- Yes --> STAGE2_ENTRY["Pass Normalized Face Chip to Stage 2\n(Augmentation Engine Pipeline)"]

    classDef step fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#fff;
    classDef check fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#fff;
    classDef fail fill:#450a0a,stroke:#f87171,stroke-width:2px,color:#fff;
    classDef pass fill:#064e3b,stroke:#34d399,stroke-width:2px,color:#fff;

    class RAW_IMG,SCRFD_DET,LANDMARKS,AFFINE_TRANSFORM,CROP_CHIP,ANTISPOOF_ENGINE step;
    class BBOX_CHECK,SPOOF_CHECK check;
    class DLQ_NO_FACE,DLQ_SPOOF fail;
    class STAGE2_ENTRY pass;
```

### 1.1 SCRFD 10G Detection & Dynamic Alignment
- **Architecture**: SCRFD (Sample and Computation Redistribution for Face Detection) with $10\text{G}$ floating-point operations backbone.
- **Affine Transformation**: Maps five facial keypoints $(x_i, y_i)_{i=1}^5$ to canonical reference coordinates $R_5$ using least-squares similarity transformation matrix $\mathbf{M} \in \mathbb{R}^{2 \times 3}$:
  $$\mathbf{M} = \arg\min_{\mathbf{M}} \sum_{i=1}^{5} \left\| \mathbf{M} \begin{bmatrix} x_i \\ y_i \\ 1 \end{bmatrix} - \begin{bmatrix} u_i \\ v_i \end{bmatrix} \right\|_2^2$$
- **Output**: Normalized $112 \times 112$ RGB face chip.

### 1.2 Anti-Spoofing Guardrail (MiniFASNet)
- Evaluates frequency-domain artifacts and depth cues.
- Rejects printed photos, tablet/smartphone screen replays, and 3D silicone masks before computing feature vectors.

---

## 2. Stage 2: Multi-Tier Biometric Augmentation Engine

To prepare classroom recognition models for environmental degradation, EAP expands a single reference face chip into **23 synthetic biometric variants** using SIMD-accelerated transformations:

```mermaid
flowchart LR
    NORM_CHIP["Normalized Face Chip\n(112 x 112 x 3)"] --> TIER1_GEN["Tier-1 Classical Generator\n(SIMD / OpenCV Acceleration)"]
    NORM_CHIP --> TIER2_GEN["Tier-2 Environmental Generator\n(Classroom Optical Emulators)"]

    subgraph Tier1_Ops["Tier-1 Synthetic Variants (14 Outputs)"]
        HFLIP["Horizontal Mirror Flip (x1)"]
        BRIGHT["Brightness Modulation (±25%) (x2)"]
        CONTRAST["Gamma / Contrast Scaling (x2)"]
        BLUR["Gaussian Blur (kernel 3x3, 5x5) (x2)"]
        MOTION["Linear Motion Blur (L=5, θ∈[0,180°]) (x3)"]
        JPEG["JPEG Compression Degradation (Q=30, Q=50) (x4)"]
    end

    subgraph Tier2_Ops["Tier-2 Synthetic Variants (9 Outputs)"]
        SUNLIGHT["Directional Window Glare Gradients (x3)"]
        OCCLUSION["Partial Hair / Glasses / Hand Masks (x3)"]
        DISTANCE["15m / 25m Distance Scaling (Rescale 24x24->112x112) (x3)"]
    end

    TIER1_GEN --> Tier1_Ops
    TIER2_GEN --> Tier2_Ops

    Tier1_Ops --> VARIANT_POOL["Combined 23 Synthetic Face Variants + 1 Original Anchor"]
    Tier2_Ops --> VARIANT_POOL

    classDef primary fill:#0891b2,stroke:#06b6d4,stroke-width:2px,color:#fff;
    classDef t1 fill:#0f172a,stroke:#3b82f6,stroke-width:2px,color:#fff;
    classDef t2 fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#fff;

    class NORM_CHIP,VARIANT_POOL primary;
    class TIER1_GEN,HFLIP,BRIGHT,CONTRAST,BLUR,MOTION,JPEG t1;
    class TIER2_GEN,SUNLIGHT,OCCLUSION,DISTANCE t2;
```

### 2.1 Variant Mathematical Formulations
1. **Linear Motion Blur Kernel**:
   $$\mathbf{K}_{L, \theta}(i, j) = \begin{cases} \frac{1}{L} & \text{if } j = i \tan\theta \text{ and } |i| \le \frac{L}{2} \cos\theta \\ 0 & \text{otherwise} \end{cases}$$
2. **Directional Window Glare Gradient**:
   $$\mathbf{I}_{\text{glare}}(x, y) = \mathbf{I}(x, y) + \alpha \cdot \left( \frac{x \cos\theta + y \sin\theta}{W} \right) \cdot \mathbf{1}_{3}$$
3. **Distance Attenuation Downsampling**:
   $$\mathbf{I}_{\text{15m}} = \text{BilinearResize}\left( \text{BilinearResize}(\mathbf{I}_{112}, 24 \times 24), 112 \times 112 \right)$$

---

## 3. Stage 3: Feature Extraction & Quality Cosine Gating

```mermaid
flowchart TD
    VAR_POOL["23 Synthetic Variants + 1 Original Anchor"] --> ADAFACE_NET["AdaFace IR-52 Neural Extractor\n(Adaptive Margin Loss Feature Network)"]
    ADAFACE_NET --> L2_NORM["L2 Vector Normalization\nv_i = f_i / ||f_i||_2"]
    
    L2_NORM --> ANCHOR_REF["Extract Anchor Vector v_anchor"]
    L2_NORM --> VAR_VECS["Variant Vectors {v_1, v_2, ..., v_23}"]

    VAR_VECS --> COSINE_CALC["Calculate Cosine Similarity S_i\nS_i = v_i · v_anchor"]
    COSINE_CALC --> GATE_CHECK{"Similarity S_i ≥ 0.48?"}

    GATE_CHECK -- "No (Corrupted Variant)" --> REJECT_VAR["Discard Variant Vector\nLog Low Cosine Margin"]
    GATE_CHECK -- "Yes (High Fidelity)" --> ACCEPT_VAR["Retain Vector in Validated Pool P_valid"]

    ACCEPT_VAR --> POOL_CHECK{"|P_valid| ≥ 15 Vectors?"}
    POOL_CHECK -- No --> DLQ_FAIL["Dead Letter Queue (DLQ)\nLog: INSUFFICIENT_AUGMENTATION_FIDELITY"]
    POOL_CHECK -- Yes --> STAGE4_ENTRY["Pass P_valid to Spherical K-Means Engine"]

    classDef step fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#fff;
    classDef check fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#fff;
    classDef fail fill:#450a0a,stroke:#f87171,stroke-width:2px,color:#fff;
    classDef pass fill:#064e3b,stroke:#34d399,stroke-width:2px,color:#fff;

    class VAR_POOL,ADAFACE_NET,L2_NORM,ANCHOR_REF,VAR_VECS,COSINE_CALC step;
    class GATE_CHECK,POOL_CHECK check;
    class REJECT_VAR,DLQ_FAIL fail;
    class ACCEPT_VAR,STAGE4_ENTRY pass;
```

- **Feature Network**: AdaFace IR-52 trained on WebFace12M with adaptive margin loss functions.
- **Normalization**: Enforces unit length $\| \mathbf{v} \|_2 = 1.0$ for fast dot-product Euclidean metric equivalence ($\|\mathbf{u} - \mathbf{v}\|^2 = 2 - 2\mathbf{u}\cdot\mathbf{v}$).
- **Cosine Quality Gate**: Verifies synthetic variants against the unaugmented original photo. Vectors falling below $S_i = 0.48$ are pruned to prevent index pollution.

---

## 4. Stage 4: Spherical K-Means Sub-Center Aggregation Engine

```mermaid
flowchart TD
    VALID_POOL["Validated Vector Pool P_valid\n(15 to 24 Unit Vectors in R^512)"] --> INIT_CENTROIDS["Initialize k=3 Centroid Candidates\n(Frontal, Left-Profile, Right-Profile)"]

    INIT_CENTROIDS --> SPHERICAL_ITER["Spherical K-Means Convergence Loop\n(Maximizing Unit Dot Product Projection)"]

    subgraph Clustering_Math["Spherical Clustering Mechanics"]
        ASSIGN["Assign Step: Cluster C_j = { v_i | argmax_j (v_i · c_j) }"]
        UPDATE["Update Step: c_j = Sum(v_i) / ||Sum(v_i)||_2"]
        DISPERSION["Check Angular Dispersion Constraint:\narccos(c_left · c_right) ≥ 25°"]
    end

    SPHERICAL_ITER --> Clustering_Math
    Clustering_Math --> CONVERGE_CHECK{"Centroids Converged?\n(||Δc_j|| < 1e-4)"}

    CONVERGE_CHECK -- No --> SPHERICAL_ITER
    CONVERGE_CHECK -- Yes --> EXTRACT_3["Extract 3 Primary Sub-Center Vectors:\n1. c_front (Frontal Canonical Pose)\n2. c_left (Left Profile Bias Pose)\n3. c_right (Right Profile Bias Pose)"]

    EXTRACT_3 --> COMMIT_DB["Stream Sub-Center Embeddings to PostgreSQL pgvector"]

    classDef primary fill:#0891b2,stroke:#06b6d4,stroke-width:2px,color:#fff;
    classDef math fill:#0f172a,stroke:#3b82f6,stroke-width:2px,color:#fff;
    classDef check fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#fff;

    class VALID_POOL,INIT_CENTROIDS,EXTRACT_3,COMMIT_DB primary;
    class Clustering_Math,ASSIGN,UPDATE,DISPERSION math;
    class CONVERGE_CHECK check;
```

### 4.1 Mathematical Formulation of Spherical K-Means ($k=3$)
Given a validated vector set $\mathcal{P} = \{\mathbf{v}_1, \mathbf{v}_2, \dots, \mathbf{v}_N\} \subset \mathbb{S}^{511}$ (where $\|\mathbf{v}_i\|_2 = 1$), Spherical K-Means optimizes three unit sub-center centroids $\{\mathbf{C}_{\text{front}}, \mathbf{C}_{\text{left}}, \mathbf{C}_{\text{right}}\}$:

$$\max_{\mathbf{C}_1, \mathbf{C}_2, \mathbf{C}_3 \in \mathbb{S}^{511}} \sum_{i=1}^{N} \max_{j \in \{1, 2, 3\}} (\mathbf{v}_i \cdot \mathbf{C}_j) \quad \text{subject to} \quad \|\mathbf{C}_j\|_2 = 1$$

To guarantee spatial diversity between profile sub-centers, the clusterer enforces an **Angular Dispersion Constraint**:
$$\theta_{\text{dispersion}} = \arccos(\mathbf{C}_{\text{left}} \cdot \mathbf{C}_{\text{right}}) \ge 25.0^\circ \quad \implies \quad \mathbf{C}_{\text{left}} \cdot \mathbf{C}_{\text{right}} \le 0.9063$$

---

## 5. Stage 5: Dynamic LRU Sub-Center Cache Engine

```mermaid
stateDiagram-v2
    [*] --> SLOT_0_LOCKED: Onboarding Ingestion
    
    state "Sub-Center Memory Pool (5 Slots Per Identity)" as Pool {
        state "Slot 0: IMMUTABLE ANCHOR\n(Write-Locked Reference Vector)" as SLOT_0_LOCKED
        state "Slot 1: Dynamic Sub-Center 1" as SLOT_1
        state "Slot 2: Dynamic Sub-Center 2" as SLOT_2
        state "Slot 3: Dynamic Sub-Center 3" as SLOT_3
        state "Slot 4: Dynamic Sub-Center 4" as SLOT_4
    }

    SLOT_0_LOCKED --> SLOT_1: Initial Spherical Clustering (c_front)
    SLOT_0_LOCKED --> SLOT_2: Initial Spherical Clustering (c_left)
    SLOT_0_LOCKED --> SLOT_3: Initial Spherical Clustering (c_right)

    state "Classroom Camera Match Ingest" as Match {
        v_edge: Edge Camera Matched Vector (Sim ≥ 0.72)
    }

    Match --> SLOT_4: Append New High-Confidence Verification Vector

    state "LRU Eviction Policy (Slot 1 - 4)" as Eviction {
        EVICT: Evict Least Recently Matched Vector (Older than 90 Days)
    }

    SLOT_4 --> Eviction: Cache Pool Capacity Reached (N = 5)
    Eviction --> SLOT_1: Replace Lowest Rank Dynamic Slot (Slot 0 Intact)
```

- **Slot 0 (Immutable Anchor)**: Created during onboarding, write-locked for 4 years. Can never be evicted by edge verification events.
- **Slots 1–4 (Dynamic LRU Entries)**: Dynamically updated when high-confidence edge verification matches ($\text{Sim} \ge 0.72$) are captured under novel lighting or pose conditions in classrooms.
- **LRU Eviction**: Maintains maximum vector search efficiency by pruning stale dynamic sub-centers unverified for 90+ consecutive days.
