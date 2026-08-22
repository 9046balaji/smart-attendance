# 04 — Embeddings, Sub-Centers and FAISS Indexing

> The mathematical reference for how SmartClass EAP turns augmented face crops into
> 512-dimensional vectors, compresses each student into three sub-centers by spherical
> k-means, and packs those vectors into a FAISS index that classroom edge nodes query.
>
> Siblings: [`01-architecture.md`](01-architecture.md) ·
> [`02-enrollment-pipeline.md`](02-enrollment-pipeline.md) ·
> [`03-augmentation.md`](03-augmentation.md) ·
> [`05-data-model.md`](05-data-model.md) ·
> [`07-edge-deployment.md`](07-edge-deployment.md) ·
> [`09-performance.md`](09-performance.md)

---

## 0. The pipeline in one picture

```mermaid
flowchart LR
    A["Source photo<br/>(1 per student)"] --> B["Detect + align<br/>112x112 BGR crop"]
    B --> C["Augmentation<br/>(doc 03)<br/>N pose/light variants"]
    C --> D["Identity gate<br/>cos >= 0.48<br/>identity_validator.py"]
    D --> E["Recognizer<br/>w600k_r50.onnx<br/>512-d L2-normalised"]
    E --> F["Spherical k-means<br/>k = 3, max_iter = 20<br/>pipeline/spherical_kmeans.py"]
    F --> G1["sub-center 0"]
    F --> G2["sub-center 1"]
    F --> G3["sub-center 2"]
    G1 --> H["FAISS IndexHNSWFlat<br/>d=512, M=32<br/>METRIC_INNER_PRODUCT"]
    G2 --> H
    G3 --> H
    H --> I["bundle:<br/>faiss_index.bin<br/>student_map.json<br/>bundle_manifest.json"]
    I --> J["Edge node<br/>max-sim over 3 sub-centers"]
```

At the scale actually measured on this deployment: **337 students × 3 sub-centers =
1011 vectors, dim 512**.

---

## 1. Embeddings

```mermaid
flowchart LR
    CROP["Aligned crop<br/>112x112x3 BGR uint8"] --> RGB["BGR to RGB"]
    RGB --> NORM["/255 then (x-0.5)/0.5<br/>maps 0..255 to -1..1"]
    NORM --> NCHW["HWC to NCHW<br/>1x3x112x112 float32"]
    NCHW --> ORT["ONNX Runtime<br/>w600k_r50"]
    ORT --> RAW["raw 512-d vector"]
    RAW --> L2["divide by L2 norm"]
    L2 --> UNIT["unit vector<br/>norm = 1.0"]
    UNIT --> IP["inner product<br/>now equals cosine"]

    style UNIT fill:#d4edda,stroke:#155724
```

### 1.1 What produces them

The recognizer is an **ArcFace-family** ONNX model consumed through
`pipeline/identity_validator.py` (`EmbeddingBackend` → `MobileFaceNetBackend`) and, on
the edge side, `edge/ghostfacenet_backbone.py` (`GhostFaceBackbone`). Both contracts are
identical and stated in the abstract base class:

> takes an aligned `112×112` BGR `uint8` face and returns an L2-normalised 512-dim
> `float32` vector.

**Which weights actually load.** `config/eap_config.yaml` sets:

```yaml
embedding:
  backend: "mobilefacenet"      # selects the backend CLASS
models:
  recognizer: "models/w600k_r50.onnx"
```

`embedding.backend` chooses the *backend class*, not the weights. The weights come from
`models.recognizer`, which is **`w600k_r50.onnx` — a ResNet-50 (~166 MB)**, not
MobileFaceNet (`w600k_mbf.onnx`, ~13 MB), despite the key's name. The config comments say
so explicitly. This is the accuracy-first choice and is defensible for offline enrollment,
but it dominates runtime — see [`09-performance.md`](09-performance.md). Pointing
`models.recognizer` at `w600k_mbf.onnx` trades accuracy for a large speedup with no code
change. Note also that the aggregator's `model_name` default is the string
`"w600k_mbf.onnx"`, which is metadata only and does **not** select a model.

### 1.2 Preprocessing

The active recognizer path is `MobileFaceNetBackend._preprocess_single` in
`pipeline/identity_validator.py`:

```python
img = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
img = img.astype(np.float32) / 255.0   # -> [0, 1]
img = (img - 0.5) / 0.5                # -> [-1, 1]
img = img.transpose(2, 0, 1)           # HWC -> CHW
img = np.expand_dims(img, axis=0)      # -> NCHW, (1, 3, 112, 112)
```

`edge/ghostfacenet_backbone.py` writes the same transform in one step as
`(img / 127.5) - 1.0`. The two are algebraically identical:

```math
\frac{p/255 - 0.5}{0.5} \;=\; \frac{2p}{255} - 1 \;=\; \frac{p}{127.5} - 1
```

> **Read the two lines together.** In the active backend the scaling is split across two
> statements, so the first line alone (`/ 255.0`) looks like the network is being fed
> $[0,1]$ — a serious bug if true. It is not; the following line completes the map to
> $[-1,1]$. This has been verified empirically rather than by inspection: embedding an
> identical crop through our path and through InsightFace's own `ArcFaceONNX` reference
> gives **cosine 0.99999988**, with a sensitivity check confirming that an unswapped BGR
> input would score 0.931 and a true $[0,1]$ input 0.887.

Formally, for a pixel $p \in \{0,\dots,255\}$:

```math
\tilde{p} \;=\; \frac{p}{127.5} - 1.0 \;\in\; [-1.0,\; 1.0]
```

Three details matter and all three are silent failure modes if you get them wrong:

1. **BGR → RGB.** OpenCV decodes BGR; the ArcFace training pipeline used RGB. Swapping
   channels shifts the embedding without raising any error — the vector is still unit
   norm, just wrong.
2. **The final range must be $[-1,1]$, not $[0,1]$.** That is what the network's first
   BatchNorm statistics expect. Stopping at `p/255.0` degrades similarity silently —
   measured at cosine 0.887 against a correctly-preprocessed reference. Whether it is
   written as one step or two does not matter; the endpoint does.
3. **HWC → NCHW.** ONNX Runtime will happily accept a `(1,112,112,3)` tensor only if the
   graph declares that layout; this one declares `(1, 3, 112, 112)`.

### 1.3 L2 normalisation: why inner product *is* cosine

The backend divides the raw 512-d output by its Euclidean norm:

```math
x \;=\; \frac{f_\theta(I)}{\lVert f_\theta(I) \rVert_2}, \qquad \lVert x \rVert_2 = 1
```

(`get_embeddings_batch` does this row-wise with
`norms = np.linalg.norm(embeddings, axis=1, keepdims=True)`.)

Cosine similarity between two vectors is

```math
\cos(u, v) \;=\; \frac{\langle u, v\rangle}{\lVert u \rVert_2 \, \lVert v \rVert_2}
```

so when both operands are unit vectors the denominator is $1$ and

```math
\cos(x, y) \;=\; \langle x, y \rangle \;=\; x^{\top} y
```

**This identity is the hinge of the whole indexing design.** It is why the FAISS index can
be built with `faiss.METRIC_INNER_PRODUCT` and still be interpreted as a cosine ranking,
and why a plain `numpy` dot product in `spherical_kmeans` is a cosine computation. Squared
Euclidean distance is then a monotone reparameterisation of the same quantity:

```math
\lVert x - y \rVert_2^2 = \lVert x \rVert^2 + \lVert y \rVert^2 - 2\langle x,y\rangle = 2 - 2\cos(x,y)
```

Every downstream number — the `identity_check_threshold: 0.48` gate, the reported top-1
cosines, the sub-center dispersion thresholds — lives in $[-1, 1]$ because of this.

Every code path re-normalises defensively rather than trusting its input:
`edge/edge_compiler.py` runs `_l2_normalize` on every row read from the Hub *and again* on
every vector just before `index.add`, because a `float32` round-trip through the database
can leave a norm at $1 \pm \epsilon$.

### 1.4 Angular-margin intuition (why ArcFace embeddings cluster the way they do)

A conventional softmax classifier scores class $j$ with $W_j^\top x + b_j$. ArcFace strips
the bias, normalises both the class weight and the feature, and rescales:

```math
\hat{W_j} = \frac{W_j}{\lVert W_j\rVert}, \quad \hat{x} = \frac{x}{\lVert x \rVert}, \quad
\hat{W_j}^{\top}\hat{x} = \cos\theta_j
```

The logit becomes a pure angle. ArcFace then inserts an **additive angular margin** $m$
into the ground-truth class only, and multiplies by a scale $s$:

```math
\mathcal{L}_{\mathrm{ArcFace}}
= -\log \frac{e^{\,s\cos(\theta_{y} + m)}}
{e^{\,s\cos(\theta_{y} + m)} + \sum_{j \neq y} e^{\,s\cos\theta_{j}}}
```

To drive the loss down the network must make $\cos(\theta_y + m)$ large, i.e. push
$\theta_y$ smaller *than it would otherwise need to* — the margin is paid in angle, on the
hypersphere, uniformly in every direction. The consequences we rely on:

- **The embedding space is a sphere, not a Euclidean cloud.** Magnitude carries no identity
  information; only direction does. Clustering must therefore be *spherical* (§2), not
  Lloyd-Euclidean.
- **Intra-class compactness is angular.** Two crops of one student sit inside a small
  angular cap — which is exactly what makes a fixed cosine threshold like `0.48` a
  meaningful global decision rule rather than a per-student one.
- **Inter-class separation is angular too**, so a threshold calibrated for a target false
  accept rate transfers across identities.

The margin buys compactness *within the training distribution*. It does not promise that a
frontal crop and a ±70° profile crop of the same person land in the same small cap — and
that gap is precisely what §2 exists to close.

---

## 2. Sub-centers: the core idea

### 2.1 Why one centroid is not enough

The naive aggregator (`pipeline/embedding_aggregator.py`, `EmbeddingAggregator`) reduces a
student's $N$ variants to a single quality-weighted mean:

```math
\bar{x} \;=\; \frac{\sum_{i=1}^{N} w_i\, x_i}{\bigl\lVert \sum_{i=1}^{N} w_i\, x_i \bigr\rVert_2},
\qquad w_i \;=\; \max\bigl(0,\; \langle x_i,\, x_{\text{source}}\rangle\bigr)
```

with weights normalised to sum to 1. (The weights are anchored to the *source* aligned face
`emb_matrix[0]` — `aggregation.weight_mode: "source_sim"` — precisely because the earlier
`centroid_sim` variant was circular: a student with uniformly poor embeddings clusters
around a poor centroid and every variant scores high against it, defeating the filter.
`uniform_fallback` catches the degenerate near-zero-weight case.)

That mean is dominated by whatever pose is most numerous, which after augmentation is
frontal. The failure is geometric, and the module docstring of
`embedding_aggregator_v2_subcenter.py` states it: if a student's variants span roughly
$\pm 70°$ of yaw, a centroid sits near the middle, so a genuine profile probe is compared
across an angle of about $35°$, giving

```math
\cos(35°) \approx 0.819
```

on synthetic ideal geometry — and that is the *optimistic* case where the mean is exactly
between two pose modes and the manifold is a clean arc. In practice the frontal-dominated
mean sits closer to frontal, the profile probe is further away still, and it falls under
`identity_check_threshold: 0.48`. The student is a false reject: present, unrecognised.

```mermaid
flowchart TB
    subgraph ONE["One centroid — profile probe REJECTED"]
        direction LR
        L1["left-profile<br/>variants"] --> M1(("single mean<br/>frontal-dominated"))
        F1["frontal<br/>variants (many)"] --> M1
        R1["right-profile<br/>variants"] --> M1
        M1 -. "large angle<br/>cos < 0.48" .-> P1{{"probe:<br/>right profile"}}
    end
    subgraph THREE["Three sub-centers — SAME probe ACCEPTED"]
        direction LR
        L2["left-profile<br/>variants"] --> C0(("sub-center A"))
        F2["frontal<br/>variants"] --> C1(("sub-center B"))
        R2["right-profile<br/>variants"] --> C2(("sub-center C"))
        C0 -. low .-> P2{{"probe:<br/>right profile"}}
        C1 -. mid .-> P2
        C2 == "small angle<br/>cos >= 0.48" ==> P2
    end
```

The decision rule at the edge is therefore a **maximum over sub-centers**, not a comparison
against a mean:

```math
s(\text{probe}) \;=\; \max_{j \in \{0,1,2\}} \; \bigl\langle q,\; c_j \bigr\rangle,
\qquad \text{accept iff } s(\text{probe}) \ge \tau,\ \ \tau = 0.48
```

The config comments label the intended semantics of the three clusters — sub-center 0
frontal, 1 left profile (yaw < −30°), 2 right profile (yaw > +30°). Treat that as
*intent*, not a guarantee: the algorithm is unsupervised and never sees a yaw label, so
cluster indices carry no fixed pose meaning. Nothing in the system depends on which index
holds which pose, because the lookup is a max over all of them.

This costs exactly 3× the vectors: `sub_center_count` is recorded in both `student_map.json`
and `bundle_manifest.json` so an edge node knows a top-1 hit is *one pose cluster of an
identity*, not the whole identity. See [`05-data-model.md`](05-data-model.md) for the
schema-v2 envelope and [`07-edge-deployment.md`](07-edge-deployment.md) for the lookup path.

### 2.2 The spherical k-means objective

Let $X = \{x_1, \dots, x_N\} \subset \mathbb{S}^{511}$ be one student's L2-normalised
variant embeddings, and let $k = 3$. We seek unit sub-centers $C = \{c_1,\dots,c_k\}$
maximising total similarity to the best-matching sub-center:

```math
\max_{\substack{c_1,\dots,c_k \\ \lVert c_j \rVert_2 = 1}}
\;\; J(C) \;=\; \sum_{i=1}^{N} \; \max_{j \in \{1,\dots,k\}} \; \bigl\langle x_i,\, c_j \bigr\rangle
```

Note that $J$ is the *training-time mirror of the inference rule*: the objective maximises
exactly the max-over-sub-centers quantity the edge node will later compute. That alignment
is the reason this clustering is the right one for this system.

Equivalently, with an assignment map $a: \{1..N\} \to \{1..k\}$,

```math
J(C, a) = \sum_{i=1}^{N} \langle x_i, c_{a(i)} \rangle
= \sum_{j=1}^{k} \sum_{i \in S_j} \langle x_i, c_j \rangle, \qquad S_j = a^{-1}(j)
```

**Assignment step.** For fixed $C$, $J$ is maximised term-by-term:

```math
a(i) \;=\; \arg\max_{j} \; \langle x_i, c_j\rangle
```

In `spherical_kmeans()` this is two lines:

```python
similarities = np.dot(embeddings, centroids.T)          # (N, K)
new_labels = np.argmax(similarities, axis=1).astype(np.int32)
```

**Update step.** For fixed $a$, maximise $\sum_{i \in S_j}\langle x_i, c_j\rangle =
\langle \sum_{i\in S_j} x_i,\; c_j\rangle$ subject to $\lVert c_j \rVert = 1$. By
Cauchy–Schwarz the inner product $\langle v, c\rangle$ over the unit sphere is maximised at
$c = v/\lVert v\rVert$, attaining $\lVert v \rVert$. Hence the exact maximiser is the
**normalised sum (equivalently, the normalised mean)**:

```math
c_j \;=\; \frac{\sum_{i \in S_j} x_i}{\bigl\lVert \sum_{i \in S_j} x_i \bigr\rVert_2}
\;=\; \frac{\mu_j}{\lVert \mu_j \rVert_2}, \qquad \mu_j = \frac{1}{|S_j|}\sum_{i\in S_j} x_i
```

In code:

```python
cluster_mean = embeddings[mask].mean(axis=0)
norm = np.linalg.norm(cluster_mean)
if norm > 1e-10:
    centroids[cluster_idx] = cluster_mean / norm
```

Each step is a coordinate-wise exact maximisation of a bounded objective
($J \le N$), so $J$ is non-decreasing and the iteration terminates. Convergence is detected
on the labels, not on $J$:

```python
if iteration > 0 and np.array_equal(labels, new_labels):
    break
```

with `max_iter = 20` (`sub_center.max_iterations`, `kmeans_max_iter`) as the hard cap.
As with all Lloyd-type alternation this reaches a **local** optimum; the initialisation
in §2.4 is what decides which one, and — critically — makes that choice deterministic.

### 2.3 Why this is not Euclidean Lloyd k-means on the sphere

The module docstring is explicit that the old implementation used sklearn's Euclidean
`KMeans` and only normalised centroids *after* convergence. The `sklearn.cluster.KMeans`
import survives in `embedding_aggregator_v2_subcenter.py` solely as a backwards-compat
availability check — it is no longer used for clustering (the `noqa: F401` comment says so),
though its absence still raises `ImportError` in the constructor.

The distinction is not cosmetic:

| | Euclidean Lloyd | Spherical k-means (this code) |
|---|---|---|
| Assignment | $\arg\min_j \lVert x_i - c_j\rVert_2$ | $\arg\max_j \langle x_i, c_j\rangle$ |
| Centroid | $\mu_j$ (arithmetic mean, **interior** to the ball) | $\mu_j / \lVert\mu_j\rVert$ (**on** the sphere) |
| Objective | minimise within-cluster variance | maximise summed cosine |
| Iterates live on | $\mathbb{R}^{512}$ | $\mathbb{S}^{511}$ |

Assignment happens to agree *if* all centroids are unit — since
$\lVert x - c\rVert^2 = 2 - 2\langle x,c\rangle$ when both are unit — but under Euclidean
Lloyd the centroids are **not** unit. The arithmetic mean of unit vectors has norm

```math
\lVert \mu_j \rVert_2 \;=\; \sqrt{\frac{1}{|S_j|^2}\sum_{p,q \in S_j}\langle x_p, x_q\rangle} \;\le\; 1
```

with equality only if every member is identical. A high-variance cluster — a wide pose
spread, precisely our profile clusters — has a *shorter* mean vector than a tight frontal
cluster. In the Euclidean assignment $\lVert x - c_j\rVert^2 = 1 + \lVert c_j\rVert^2 -
2\langle x, c_j\rangle$, the $\lVert c_j\rVert^2$ term differs per cluster, so points get
pulled toward whichever centroid happens to have the smaller norm regardless of angle. High
pose variance systematically distorts the partition — exactly backwards for a system whose
whole purpose is representing pose variance. Normalising only at the end cannot repair a
partition that was already computed wrong.

### 2.4 Initialisation: farthest-point (maximin), and the order-invariance bug

**This section documents a real defect that was found, measured, and fixed. Read it before
touching `spherical_kmeans.py`.**

#### The bug

Initialisation used to pick starting centroids with `rng.choice` — a seeded random draw of
row **indices**. A seed fixes *which positions* are drawn, not *which vectors*. So the
result was a function of the order rows happened to arrive in.

That order is not stable across producers. Two independent components build the vectors an
edge node loads:

- **enrollment** — `SubCenterEmbeddingAggregator.add_student` in
  `pipeline/embedding_aggregator_v2_subcenter.py`, called from `enroll.py`, stacking
  variants in generation order;
- **recompile** — `compile_edge_bundle` in `edge/edge_compiler.py`, reading
  `get_active_embedding_rows_for_target`, ordered by `(student_id, session_version, id)`.

`FaceEmbedding.id` is a **`uuid4`**. Sorting by it is effectively a random permutation
relative to the order enrollment generated the variants in. Same student, same vectors,
two different orderings — and therefore two different clusterings.

Measured consequences on real data:

- The enrollment bundle and the Hub-recompiled bundle were **DIVERGENT**, with
  **per-sub-center cosines of 0.61–0.99** between them for the same student.
- A **mere permutation** of the identical vector set moved sub-centers by cosine
  **0.79–0.99**.

The second point is the alarming one. A 0.61 cosine between "the same student's sub-center"
computed two ways is a materially different vector — and since accept/reject at the door is
a threshold on cosine, it is a different decision. Worse, the failure was **silent and
retroactive**: a database restore that reassigned `uuid4` primary keys would change the
deployed sub-centers of every already-enrolled student, with nothing in the logs, no
checksum mismatch anyone would look at, and no error. The bundle would simply start
behaving differently at the classroom door.

#### The fix

`_farthest_point_init(embeddings, k)` — content-derived **farthest-point (maximin)**
selection, seeded from the direction least aligned with the cohort mean.

Compute the mean direction of the student's own variants:

```math
m \;=\; \frac{1}{N}\sum_{i=1}^{N} x_i, \qquad
\hat{m} \;=\; \begin{cases} m / \lVert m \rVert_2 & \lVert m \rVert_2 > 10^{-10} \\ m & \text{otherwise}\end{cases}
```

Pick the first centroid as the **most extreme pose relative to that mean** — the row with
the smallest projection onto $\hat m$:

```math
i_1 \;=\; \arg\min_{i} \; \langle x_i, \hat{m}\rangle
```

Then repeat maximin selection: take the row whose *best* similarity to anything chosen so
far is *smallest*.

```math
i_{t+1} \;=\; \arg\min_{i} \; \max_{s \le t} \; \bigl\langle x_i, x_{i_s} \bigr\rangle,
\qquad t = 1, \dots, k-1
```

Implemented with a running maximum, so it is $O(Nk)$ dot products, not $O(N^2)$:

```python
chosen = [int(np.argmin(embeddings @ mean_direction))]
best_sim = embeddings @ embeddings[chosen[0]]
while len(chosen) < k:
    nxt = int(np.argmin(best_sim))
    chosen.append(nxt)
    best_sim = np.maximum(best_sim, embeddings @ embeddings[nxt])
```

#### Why it is order-invariant

Every quantity in the selection is a function of the vector **set**, never of a position:

- $\hat m$ is a mean — permutation-invariant by construction.
- $\arg\min_i \langle x_i, \hat m\rangle$ selects by *value*. Permuting rows permutes the
  score vector identically, so the same *vector* wins, whatever index it now sits at.
- The maximin recursion depends only on already-chosen **vectors** and pairwise inner
  products, both permutation-equivariant.
- `best_sim` is updated with `np.maximum`, and $\max$ is commutative and associative — the
  running value does not depend on the order the centroids were folded in.

The one residual dependence is **tie-breaking**: `np.argmin` returns the lowest index among
exact ties, so a perfect tie could resolve differently under permutation. The docstring
addresses this directly — it matters only for exactly-equal float32 similarities, which for
distinct face embeddings does not occur in practice.

The same reasoning is applied to **empty-cluster and collapsed-cluster reseeding**, which
was the other place a random index could leak in. `_least_covered_row` picks, by value, the
row worst served by the current centroids:

```math
r^{*} \;=\; x_{\,\arg\min_i \; \max_j \langle x_i, c_j\rangle}
```

```python
best_sim = (embeddings @ centroids.T).max(axis=1)
return embeddings[int(np.argmin(best_sim))].copy()
```

This fires in two branches: a cluster that becomes **empty** (`not np.any(mask)`), and a
cluster whose mean has **near-zero norm** (`norm <= 1e-10` — members almost perfectly
antipodal, so they cancel). Both log a warning and reseed deterministically. Choosing the
least-covered row is also the greedy move that most improves $J$, since that row is the one
currently contributing least.

`random_state` (default `42`, from `random_seed: 42` / `sub_center.random_state: 42`) is
**retained for API compatibility but no longer affects the result**. Both
`SubCenterEmbeddingAggregator._apply_spherical_kmeans` and `edge_compiler` still pass it;
it is threaded through and ignored. Do not read its presence in a call site as evidence
that output depends on it.

> **Stale comment warning.** The `sub-center` branch of `edge/edge_compiler.py` still
> carries an inline comment claiming "the seeded k-means init makes the result
> order-dependent, so a reordering here would silently produce different vectors than
> enrollment did." That comment describes the *pre-fix* behaviour and is now incorrect. The
> code is fine; only the comment is out of date.

#### Verified outcomes after the fix

| Property | Before | After |
|---|---|---|
| Enrollment bundle vs Hub recompile | **DIVERGENT**, per-sub-center cosines 0.61–0.99 | **IDENTICAL** — 337/337 students match within `1e-5`, max absolute element difference **7.451e-08** (float32 epsilon) |
| Permutation stability | sub-centers moved by cosine 0.79–0.99 | 20 random permutations, **minimum best-match cosine 0.99999994** |
| Rank-1 self-recognition | 100.00% | **100.00%** (no regression) |
| Mean top-1 cosine | 0.9455 | 0.9449 |
| Min top-1 cosine | 0.8951 | **0.8995** (improved) |

`7.451e-08` is float32 round-off, not algorithmic disagreement: the two producers are now
computing the same thing and differing only in floating-point accumulation order. The
mean-cosine change of `0.9455 → 0.9449` is noise at this magnitude, and the *minimum* — the
number that actually governs whether anyone gets falsely rejected — moved the right way.

### 2.5 The degenerate case: $N \le k$

If a student yields fewer valid variants than $k$, clustering is meaningless — you cannot
split 2 points into 3 non-empty clusters. `spherical_kmeans` short-circuits before any
iteration, logs a warning, and pads:

```python
if n_samples <= k:
    centroid = embeddings.mean(axis=0)
    norm = np.linalg.norm(centroid)
    centroid = centroid / norm if norm > 1e-10 else centroid
    sub_centers = np.vstack([embeddings, np.tile(centroid, (k - n_samples, 1))])
    cluster_labels = np.arange(n_samples)
    return sub_centers, cluster_labels
```

So the first $N$ sub-centers are the embeddings themselves and the remaining $k-N$ are
copies of the normalised mean. Properties worth knowing:

- The output shape is **always** $(k, 512)$. Downstream code — the FAISS layout, the
  `embedding_indices` list, the schema-v2 validator that enforces
  `len(indices) == k` — can assume a fixed stride of 3 vectors per student unconditionally.
- Duplicate padded vectors in the index are harmless: a max over sub-centers is unaffected
  by repeated entries, and they occupy the same angular position.
- `cluster_labels` has length $N$, so per-cluster size reporting stays consistent.
- The near-zero-norm guard means the padding is a valid unit vector or, in the pathological
  cancellation case, the raw mean — never a division by zero.
- This is also a **data-quality signal**. A student here has essentially no pose coverage;
  their recognition rests on one or two crops. Surface it from the enrollment report (see
  [`02-enrollment-pipeline.md`](02-enrollment-pipeline.md)) rather than letting the warning
  scroll past.

### 2.6 Angular-dispersion repulsion

Lloyd's algorithm has no term preventing two sub-centers from converging on nearly the same
direction. If they do, the student effectively has fewer than $k$ distinct pose
representatives — you pay 3× the memory for 1× the coverage, and the profile-probe failure
of §2.1 returns. A single post-convergence repulsion pass counteracts this. The thresholds
below are read from the code, not chosen for this document:

```python
if k > 1:
    for i in range(k):
        repulsion = np.zeros_like(centroids[i])
        for j in range(k):
            if i != j:
                dot_sim = float(np.dot(centroids[i], centroids[j]))
                if dot_sim > 0.75:                     # collapse threshold
                    repulsion += (dot_sim - 0.75) * centroids[j]
        centroids[i] = centroids[i] - 0.20 * repulsion  # repulsion strength
        c_norm = np.linalg.norm(centroids[i])
        if c_norm > 1e-10:
            centroids[i] /= c_norm
```

In closed form, with collapse threshold $\theta = 0.75$, strength $\eta = 0.20$, and
$\rho(z) = \max(0,\, z - \theta)$ a hinge:

```math
c_i' \;=\; c_i \;-\; \eta \sum_{j \ne i} \rho\bigl(\langle c_i, c_j\rangle\bigr)\, c_j,
\qquad c_i \leftarrow \frac{c_i'}{\lVert c_i' \rVert_2}
```

Reading it:

- **The hinge makes it inactive by default.** If all pairwise similarities are $\le 0.75$
  the sub-centers are already well dispersed, $\rho \equiv 0$, and the pass is the identity
  map. It only engages on genuine collapse.
- **The force is proportional to the excess** $\langle c_i,c_j\rangle - 0.75$, so
  near-duplicates are pushed apart hard and marginal cases barely at all.
- **Subtracting a multiple of $c_j$** removes part of $c_i$'s component along $c_j$ — the
  operation is a partial Gram–Schmidt deflation, decreasing the inner product and thus
  increasing the angle.
- **Renormalisation returns to $\mathbb{S}^{511}$**, keeping the inner-product-equals-cosine
  invariant of §1.3 intact for everything downstream.
- **One pass, single update, no iteration to a fixed point.** $\eta = 0.20$ is deliberately
  small: this is a nudge away from degeneracy, not a second optimiser. It slightly reduces
  $J$ by design, trading a little fit for guaranteed angular coverage.
- **It is order-invariant too.** Every $c_i'$ is computed from the *pre-update* `centroids`
  values within the loop body it reads, and the sum over $j$ is commutative — consistent
  with the §2.4 guarantee that the whole routine is a pure function of the vector set.

`spherical_kmeans` is the **single source of truth** for all of this. Its module docstring
states the reason plainly: if enrollment and the edge compiler each carried their own
clustering code they would drift, and a recompiled bundle would silently stop matching the
enrolled one. Both call this one function. Do not fork it.

---

## 3. FAISS indexing

```mermaid
flowchart TD
    V["1011 unit vectors<br/>337 students x 3"] --> SEL{"index_type"}
    SEL -->|"hnsw (default)"| H["IndexHNSWFlat<br/>512, M=32, METRIC_INNER_PRODUCT"]
    SEL -->|hnsw_sq8| SQ["IndexHNSWSQ<br/>d, qtype, M, metric"]
    SEL -->|flat| F["IndexFlatIP<br/>exact search"]

    H --> HP["efConstruction=200<br/>efSearch=64"]
    SQ --> TR{"is_trained?"}
    TR -->|no| TRAIN["train on the full matrix<br/>learns per-dim ranges"]
    TRAIN --> ADD
    HP --> ADD["add vectors"]
    F --> ADD
    ADD --> WRITE["faiss_index.bin<br/>+ manifest index block"]

    style TRAIN fill:#fff3cd,stroke:#856404
    style WRITE fill:#d4edda,stroke:#155724
```

`IndexHNSWSQ` is **untrained on construction**. Calling `add()` first raises; the compiler therefore
collects all vectors, trains, then adds in one batch. Passing a quantizer object to the constructor
is not a valid overload — that mistake made the option unusable.

### 3.1 The index that is actually built

Both producers construct the same thing —
`SubCenterEmbeddingAggregator.__init__` and `edge_compiler._build_index`:

```python
index = faiss.IndexHNSWFlat(512, hnsw_M, faiss.METRIC_INNER_PRODUCT)
index.hnsw.efConstruction = hnsw_efConstruction
index.hnsw.efSearch = hnsw_efSearch
```

with `config/eap_config.yaml`:

```yaml
hnsw:
  enabled: true
  M: 32
  efConstruction: 200
  efSearch: 64
```

`METRIC_INNER_PRODUCT` on L2-normalised vectors is cosine ranking — §1.3. No separate
normalisation layer, no metric conversion: because $\lVert x \rVert = 1$ the raw inner
product FAISS returns *is* the cosine, directly comparable to `identity_check_threshold: 0.48`.

`_build_index` returns both the index and **the concrete class name actually built**, so
the manifest records what an edge node will load rather than what was requested. That name
is written to `bundle_manifest.json` under `index.type`, alongside `metric`, `dim`,
`hnsw_M`, `hnsw_efConstruction`, `hnsw_efSearch` (the HNSW fields are `None` for
`IndexFlatIP`). Without it a node cannot distinguish `IndexHNSWFlat` from `IndexFlatIP`
and has no basis for setting `efSearch`. `SubCenterEmbeddingAggregator.save_bundle` records
the same via `self._index_type` — deliberately the built type, not a hardcoded guess.

### 3.2 How HNSW works

**H**ierarchical **N**avigable **S**mall **W**orld is a layered proximity graph. Vectors are
nodes; edges connect approximate neighbours. Each vector is inserted at a maximum level
drawn from a geometric distribution, so layer occupancy decays exponentially — the top
layer holds a handful of long-range hubs, the bottom layer holds everything.

```mermaid
flowchart TB
    subgraph L2["Layer 2 — sparse, long hops"]
        direction LR
        A2(("a")) --- B2(("b"))
    end
    subgraph L1["Layer 1 — intermediate"]
        direction LR
        A1(("a")) --- C1(("c")) --- B1(("b")) --- D1(("d"))
    end
    subgraph L0["Layer 0 — every vector, M=32 neighbours each"]
        direction LR
        A0(("a")) --- E0(("e")) --- C0(("c")) --- F0(("f"))
        C0 --- B0(("b")) --- G0(("g")) --- D0(("d")) --- H0(("h"))
    end
    ENTRY["query q"] --> A2
    A2 -. "descend at<br/>local optimum" .-> A1
    A1 -. descend .-> C0
    C0 ==> RES["best-first beam<br/>width = efSearch = 64<br/>-> top-k by inner product"]
```

Search: enter at the top layer's entry point, greedily walk to the neighbour with the
highest inner product to the query until no neighbour improves, then drop a layer and
repeat. On layer 0 the greedy walk becomes a **best-first beam search** with a candidate
queue of size `efSearch`. The upper layers are a coarse-to-fine zoom that gets the search
into the right neighbourhood in a logarithmic number of hops instead of scanning linearly.

**Parameters, and what each buys:**

| Parameter | Value | Effect |
|---|---|---|
| `M` | **32** | Neighbours retained per node per layer. Higher = denser graph, better recall, more RAM and slower build. Config comment: "graph connectivity (higher = more accurate, more RAM)". |
| `efConstruction` | **200** | Beam width while *inserting*. Higher = better-quality edges, slower build. Paid once, at compile time. |
| `efSearch` | **64** | Beam width while *querying*. **The recall/latency dial.** |

**The `efSearch` trade-off.** It bounds how many candidates the layer-0 search keeps alive.
Raising it explores more of the graph, making it likelier the true nearest neighbour is
found, at proportionally more distance computations. Lowering it returns faster and risks
the greedy walk stopping in a local optimum and missing the true top-1. It is a
**query-time** parameter — mutable on a loaded index without rebuilding, which is exactly
why the manifest ships it: an edge node reads `hnsw_efSearch` and reproduces the intended
recall, and an operator can retune per node without recompiling a bundle. Also note
`efSearch` must be $\ge k$ for a $k$-NN query to be able to return $k$ results.

At the measured scale this deployment is nowhere near needing the graph: **1011 vectors**.
The config comment sets the intent — "at 5000+ students × K sub-centers, HNSW achieves ~10×
speedup with >99% recall". HNSW is here for the scale the design targets, not the scale it
currently runs at. See [`09-performance.md`](09-performance.md); do not extrapolate
approximate-search wins from 1011 vectors.

### 3.3 `IndexFlatIP` — exact search

```python
return faiss.IndexFlatIP(512), "IndexFlatIP"
```

Selected when `use_hnsw` is false and `index_type` is neither `"hnsw"` nor `"hnsw_sq8"`.
It stores raw float32 vectors and computes every inner product on every query: a dense
$(n_q \times 512) \cdot (512 \times N)$ matrix product. Exact — **100% recall by
construction**, no approximation, no tuning knobs. Cost is $O(N \cdot d)$ per query with
memory $4Nd$ bytes; at $N = 1011, d = 512$ that is about **2.07 MB**, trivially small.

Use it as the ground truth when auditing HNSW recall, or on small deployments where
approximate search buys nothing. `IndexFlatIP` is also the historical default and remains
what the older `EmbeddingAggregator` docstring describes.

### 3.4 `IndexHNSWSQ` — 8-bit scalar quantization

Selected by `index_type == "hnsw_sq8"`:

```python
index = faiss.IndexHNSWSQ(
    512,
    faiss.ScalarQuantizer.QT_8bit,
    hnsw_M,
    faiss.METRIC_INNER_PRODUCT,
)
index.hnsw.efConstruction = hnsw_efConstruction
index.hnsw.efSearch = hnsw_efSearch
```

Scalar quantization learns a per-dimension range $[\mathrm{lo}_d, \mathrm{hi}_d]$ from the
training data and stores each component as one byte instead of four:

```math
q_d(x) = \left\lfloor 255 \cdot \frac{x_d - \mathrm{lo}_d}{\mathrm{hi}_d - \mathrm{lo}_d} \right\rceil \in \{0,\dots,255\}
```

Four bytes per component become one — the **~75% memory reduction** the log message states.
The cost is quantization error in each inner product; on unit vectors, where every component
sits in $[-1,1]$ and the useful dynamic range is narrow, 8 bits is usually ample.

**Two API facts, both previously wrong, both now called out in the code:**

1. **The constructor is `(d, qtype, M, metric)`.** It does **not** take a quantizer object.
   The index was previously constructed by passing a quantizer, which made the whole
   `hnsw_sq8` path unusable.
2. **It must be `train()`ed before the first `add()`.** Unlike `IndexHNSWFlat` and
   `IndexFlatIP`, a scalar-quantized index is untrained on construction — it has not yet
   learned its per-dimension ranges. The caller handles this generically:

   ```python
   if pending_vectors:
       matrix = np.vstack(pending_vectors).astype(np.float32)
       if not index.is_trained:
           # Scalar-quantized indexes learn their per-dimension ranges here.
           index.train(matrix)
       index.add(matrix)
   ```

   The `is_trained` guard is why the same code path serves all three index types: flat
   indexes report `is_trained == True` and skip straight to `add`. Note the consequence —
   vectors are accumulated in `pending_vectors` and added in **one batch**, because
   training needs the full set before any insertion.

### 3.5 Choosing an index

| Index | Metric | Exact? | Memory (1011×512) | Needs `train()` | When |
|---|---|---|---|---|---|
| `IndexFlatIP` | IP | yes | ~2.07 MB | no | small $N$; recall ground truth |
| `IndexHNSWFlat` | IP | approx | ~2.07 MB + graph | no | **default**; scales to 5000+ students |
| `IndexHNSWSQ` (QT_8bit) | IP | approx + quantized | ~75% less for vectors | **yes** | memory-constrained edge hardware |

HNSW's graph is additional memory on top of the stored vectors, roughly proportional to
$M$ — which is why `IndexHNSWSQ` shrinks the *vector* storage but not the graph.

---

## 4. Measured behaviour

```mermaid
flowchart LR
    subgraph CTRL["Control: enrollment portraits"]
        C1["337 probes"] --> C2["rank-1 337/337<br/>100.00%"]
        C2 --> C3["mean cos 0.9449<br/>min 0.8995"]
    end

    subgraph FIELD["Field: classroom photos"]
        F1["342 detected faces"] --> F2["only 32 reach 0.48<br/>9.4%"]
        F2 --> F3["mean cos 0.2483<br/>median 0.1998"]
    end

    C3 --> WHY["Same index, same models,<br/>same search path"]
    F3 --> WHY
    WHY --> CAUSE["The only variable is<br/>the image: 90% of faces<br/>are under 60 px"]

    style C2 fill:#d4edda,stroke:#155724
    style F2 fill:#f8d7da,stroke:#721c24
    style CAUSE fill:#fff3cd,stroke:#856404
```

All figures below are verified measurements from this deployment. Nothing here is
estimated, extrapolated, or borrowed from a paper.

### 4.1 Self-recognition on the compiled bundle

Query each student's own enrollment embedding against the compiled index:

| Metric | Value |
|---|---|
| Bundle size | 337 students × 3 sub-centers = **1011 vectors**, dim 512 |
| Rank-1 self-recognition | **337/337 = 100.00%** |
| Mean top-1 cosine | **0.9449** |
| p05 top-1 cosine | **0.9228** |
| Min top-1 cosine | **0.8995** |
| Above the `0.48` gate | **100%** |

Even the worst student clears the threshold by a wide margin: $0.8995$ against $\tau =
0.48$. This validates the *bundle* — embeddings extracted, clustered, indexed and retrieved
without loss. It is a **necessary, not sufficient** condition, and it is not a field
accuracy number: probe and gallery come from the same source photo.

### 4.2 Real classroom probes — a different, harder regime

Faces detected in actual classroom capture, matched against the same bundle:

| Metric | Value |
|---|---|
| Detected faces | **342** |
| Mean top-1 cosine | **0.2483** |
| Median top-1 cosine | **0.1998** |
| p95 top-1 cosine | **0.5591** |
| Reaching cosine ≥ 0.48 | **32/342 = 9.4%** |

Set beside §4.1 — mean 0.9449 versus 0.2483 — the gap is the entire difference between
validating a pipeline and deploying a system.

**Face size dominates.** Stratifying the same 342 probes by detected face pixel size:

| Face size | Mean top-1 cosine | Pass rate (≥ 0.48) |
|---|---|---|
| < 40 px | **0.161** | **0.0%** |
| 40–60 px | **0.277** | **6.9%** |
| 60–80 px | **0.505** | **63.3%** |
| > 120 px | **0.652** | **100.0%** |

This is monotone and steep, and it is the single most actionable finding in this document.
The recognizer consumes a `112×112` aligned crop; a 40-pixel detection must be upsampled
nearly 3×, inventing detail that was never captured. No amount of clustering, indexing, or
threshold tuning recovers information the sensor did not record.

**The implication is that the binding constraint is optical, not algorithmic.** Above 120 px
the system is at 100%. Below 40 px it is at 0%. Camera placement, resolution and zoom
decide which regime a classroom sits in — the embedding and indexing stack described in this
document is already performing at its ceiling on large faces. Lowering $\tau$ below 0.48 to
chase the 9.4% would trade false rejects for false accepts against a 337-identity gallery,
which is the wrong trade at a door. See [`07-edge-deployment.md`](07-edge-deployment.md)
and [`09-performance.md`](09-performance.md).

### 4.3 Reproducibility

| Check | Result |
|---|---|
| 20 random permutations of input rows | min best-match cosine **0.99999994** |
| Enrollment bundle vs Hub recompile | **337/337 within 1e-5**; max abs element diff **7.451e-08**; verdict **IDENTICAL** |
| Recognition regression from the init change | none — rank-1 **100.00%**; mean **0.9455 → 0.9449**; min **0.8951 → 0.8995** |

A recompile from the Hub is now bit-comparable to the enrolled bundle to float32 epsilon.
That is the property the whole of §2.4 exists to guarantee.

---

## 5. Parameter reference

Every value below is read from `config/eap_config.yaml` or a code default. Nothing is invented.

| Parameter | Value | Source |
|---|---|---|
| Embedding dimension | `512` | `EMBEDDING_DIM`; `embedding_dim` |
| Input crop | `112×112` BGR uint8 → `(1,3,112,112)` float32 | backend contract |
| Pixel normalisation | `[-1, 1]`, as `/255` then `(x-0.5)/0.5` | `MobileFaceNetBackend._preprocess_single` (active); `GhostFaceBackbone.preprocess` writes it as `(p/127.5)-1.0` |
| Recognizer weights | `models/w600k_r50.onnx` (ResNet-50) | `models.recognizer` |
| Backend class selector | `"mobilefacenet"` (class only, **not** the weights) | `embedding.backend` |
| Identity gate | `identity_check_threshold: 0.48` | `pipeline` section |
| Sub-centers per student | `k: 3` | `sub_center.k`; `k_sub_centers` |
| K-means algorithm | `"spherical"` | `sub_center.kmeans_algorithm` |
| Max iterations | `20` | `sub_center.max_iterations`; `kmeans_max_iter` |
| Random seed | `42` (retained for API compat; **no effect on output**) | `random_seed`; `sub_center.random_state` |
| Collapse threshold | `0.75` | `spherical_kmeans` repulsion pass |
| Repulsion strength | `0.20` | `spherical_kmeans` repulsion pass |
| Numerical norm floor | `1e-10` | `spherical_kmeans`, aggregators |
| HNSW enabled | `true` | `hnsw.enabled` |
| HNSW `M` | `32` | `hnsw.M`; `hnsw_M` |
| HNSW `efConstruction` | `200` | `hnsw.efConstruction` |
| HNSW `efSearch` | `64` | `hnsw.efSearch` |
| FAISS metric | `METRIC_INNER_PRODUCT` | both producers |
| Aggregation weight mode | `"source_sim"` | `aggregation.weight_mode` |

### Bundle artefacts

| File | Contents |
|---|---|
| `faiss_index.bin` | the serialized index (`faiss.write_index`) |
| `student_map.json` | schema v2 — `embedding_indices[]`, `embedding_idx` (v1 compat), `sub_center_count`, `sessions[]` |
| `bundle_manifest.json` | `schema_version`, counts, `index.{type,metric,dim,hnsw_*}`, SHA-256 of the other two files |

Both producers checksum `faiss_index.bin` and `student_map.json` with SHA-256, so a bundle
is self-describing and tamper-evident. Layout details: [`05-data-model.md`](05-data-model.md).

---

## 6. Source map

| File | Role |
|---|---|
| `pipeline/spherical_kmeans.py` | **single source of truth** for clustering — `_farthest_point_init`, `_least_covered_row`, `spherical_kmeans` |
| `pipeline/embedding_aggregator_v2_subcenter.py` | `SubCenterEmbeddingAggregator`, `StudentEntry`, schema-v2 bundle writer (enrollment path) |
| `pipeline/embedding_aggregator.py` | legacy single-centroid `EmbeddingAggregator`, quality-weighted mean |
| `pipeline/identity_validator.py` | `EmbeddingBackend` ABC, `MobileFaceNetBackend`, `IdentityValidator` |
| `edge/edge_compiler.py` | `compile_edge_bundle`, the `sub-center` branch, `_build_index` (recompile path) |
| `edge/ghostfacenet_backbone.py` | `GhostFaceBackbone`, `EdgeModelSpec`, preprocessing reference |
| `config/eap_config.yaml` | `embedding`, `aggregation`, `sub_center`, `hnsw`, `models` |

**Invariants — break these and the system fails silently, not loudly:**

1. Every vector reaching FAISS is L2-normalised. Inner product means cosine only under this.
2. Clustering lives in `spherical_kmeans.py` and nowhere else. A second copy will drift and
   a recompiled bundle will stop matching the enrolled one.
3. Initialisation and reseeding select by **value**, never by index. Order-invariance is the
   guarantee that a database restore cannot change a deployed bundle.
4. `sub_center_count` must be recorded in the manifest. Without it an edge node cannot tell a
   3-sub-center bundle from a 3-session bundle and mis-reads its own index layout.
5. Scalar-quantized indexes must be `train()`ed before the first `add()`.
