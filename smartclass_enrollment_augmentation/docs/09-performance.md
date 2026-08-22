# 09 — Performance, Profiling and Capacity Planning

This is the performance reference for SmartClass EAP enrollment. Everything below
comes from a single instrumented run; nothing here is estimated unless the text
says so explicitly.

**Reference hardware and runtime**

| Item | Value |
|---|---|
| GPU | NVIDIA GeForce RTX 4050 **Laptop** GPU, 6141 MiB |
| Driver | 591.86 |
| Runtime | `onnxruntime-gpu` 1.19.0, CUDA 12 wheels |
| Cohort | 360 students, 337 enrolled |
| Wall clock | 6m10s – 6m15s |

Related: [`01-architecture.md`](01-architecture.md) ·
[`02-enrollment-pipeline.md`](02-enrollment-pipeline.md) ·
[`03-augmentation.md`](03-augmentation.md) ·
[`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md) ·
[`06-quality-and-validation.md`](06-quality-and-validation.md) ·
[`08-operations.md`](08-operations.md)

---

## 1. The measured profile

Stage names below are the literal strings passed to
`PipelineProfiler.time_stage()` in `pipeline/orchestrator.py`.

| Stage | Total ms | % wall | Mean ms | p95 ms |
|---|---:|---:|---:|---:|
| `gpu_batch_validate` | 340 596 | **87.8%** | 3784.4 | 6294.6 |
| `preprocess_quality` | 16 945 | 4.4% | 47.1 | 25.9 |
| `hub_db_write` | 9 521 | 2.5% | 28.2 | 38.4 |
| `tier2_augment` | 3 405 | 0.9% | 10.1 | 10.5 |
| `tier1_augment` | 1 967 | 0.5% | 5.8 | 6.5 |
| `subcenter_aggregate` | 451 | 0.1% | 1.3 | 1.6 |

```mermaid
pie showData title Wall-clock distribution, 360-student GPU run
    "gpu_batch_validate 87.8%" : 87.8
    "preprocess_quality 4.4%" : 4.4
    "hub_db_write 2.5%" : 2.5
    "tier2_augment 0.9%" : 0.9
    "tier1_augment 0.5%" : 0.5
    "subcenter_aggregate 0.1%" : 0.1
```

There is exactly one bottleneck. Every other stage combined is 8.4% of wall clock.
Optimising augmentation, quality checks or database writes cannot produce a
meaningful speedup — the arithmetic ceiling for perfecting *all* of them is ~8%.

### Two outliers worth reading correctly

- `gpu_batch_validate` ranges **285.8 ms → 31 306.8 ms**. The 31.3 s maximum is the
  *first* chunk: ONNX Runtime's default `cudnn_conv_algo_search: EXHAUSTIVE` benchmarks
  every cuDNN convolution algorithm before the first forward pass. Against a 3784.4 ms
  mean, that single call is roughly 8× the steady-state cost — a warm-up artefact, not
  a per-chunk cost.
- `preprocess_quality` shows a mean of 47.1 ms against a **p95 of 25.9 ms** — the mean
  exceeds p95 because one call took **9031.2 ms** (first-call model warm-up). Read the
  p95, not the mean, for this stage.

Both cases are why the profiler records min/max/mean/p95 rather than a single average.

### Why `gpu_batch_validate` dominates

Per student the pipeline produces ~45 candidate variants (Tier-1 classical + Tier-2
pose/geometry; see [`03-augmentation.md`](03-augmentation.md)). Measured acceptance was
**44.7 accepted variants/student at a 98.6% accept rate**. Every candidate — accepted
or not — must be embedded before it can be scored, because acceptance *is* the cosine
similarity of its embedding against the source embedding.

360 students × ~45 candidates ≈ **~16 000 forward passes** through
`models/w600k_r50.onnx` — a ResNet-50, 166.3 MB of weights. The run executed
**90 chunks** at `batch_chunk_size: 4`.

```mermaid
flowchart TD
    A["students CSV — 360 rows"] --> B["chunk loop<br/>batch_chunk_size: 4 — 90 chunks"]
    B --> C["per student in chunk"]
    C --> D["preprocess_quality<br/>detect + align + quality gates"]
    D --> E["tier1_augment<br/>ThreadPoolExecutor(max_workers=4)"]
    E --> F["tier2_augment<br/>pose / geometry warps"]
    F --> G["all_candidates — ~45 per student"]
    G --> H["flat_faces — ~180 crops per chunk"]
    H --> I["gpu_batch_validate<br/>validator.get_embeddings_batch(flat_faces)"]
    I --> J["~16 000 ResNet-50 forward passes<br/>across the cohort — 87.8% of wall clock"]
    J --> K["cosine sims vs source_embedding<br/>threshold 0.48"]
    K --> L["subcenter_aggregate — K-Means k=3"]
    L --> M["hub_db_write"]
    classDef hot fill:#b3261e,stroke:#7f1d1d,color:#ffffff
    class I,J hot
```

The optional secondary CVLFace validator, when available, runs a **second**
`get_embeddings_batch()` over the same `flat_faces` inside the same timer — so the
stage total covers both passes when that validator is enabled.

---

## 2. Profiling

### How it works

`pipeline/pipeline_profiler.py` is a dependency-free timer collector:

- `StageTimer` — a context manager wrapping `time.perf_counter()`; on `__exit__` it
  calls `profiler.record_stage(name, elapsed_ms)`.
- `PipelineProfiler.time_stage(name)` — returns that context manager. This is the only
  call-site pattern in the orchestrator: `with self.profiler.time_stage("tier1_augment"):`.
- `record_model(name, ms)` — a parallel channel for per-model inference latency,
  reported in a separate table.
- `start_batch()` / `end_batch(total_students)` — bracket the whole run and produce
  `batch_duration_sec` and `throughput_students_per_sec`.
- `get_stage_stats()` — per stage: `count`, `total_ms`, `mean_ms`, `min_ms`, `max_ms`,
  `p95_ms`. p95 uses index `max(0, int(n * 0.95) - 1)` on the sorted list — a nearest-rank
  estimate, so for small `n` it is coarse. This is why `preprocess_quality` can show a
  p95 *below* its mean.
- `format_markdown_table()` — the human-readable console report.
- `export_json(path)` — the machine-readable artefact.

Profiling is gated by `pipeline.enable_profiling` (defaults to `True`):

```python
self.profiler = PipelineProfiler(enabled=pipeline_cfg.get("enable_profiling", True))
```

When disabled, `record_stage` / `record_model` become no-ops — the timers still
construct, but nothing accumulates.

### `telemetry_profile.json`

Written unconditionally at the end of every batch run, in `pipeline/orchestrator.py`:

```python
self.profiler.end_batch(self.stats["total"])
telemetry_path = os.path.join(output_dir, "telemetry_profile.json")
self.profiler.export_json(telemetry_path)
self.stats["telemetry"] = self.profiler.get_summary_report()
```

So it lands in the run's **`output_dir`** — the same directory as the FAISS bundle —
and the same dict is also embedded in `stats["telemetry"]`.

Shape:

```json
{
  "total_students": 360,
  "batch_duration_sec": 388.09,
  "throughput_students_per_sec": 0.93,
  "stages": {
    "gpu_batch_validate": {
      "count": 90, "total_ms": 340596, "mean_ms": 3784.4,
      "min_ms": 285.8, "max_ms": 31306.8, "p95_ms": 6294.6
    }
  },
  "models": {}
}
```

**How to read it.** Sort `stages` by `total_ms`, not by `mean_ms` — a stage called
16 000 times at 1 ms costs more than one called twice at 3 s. Then compare `mean_ms`
against `p95_ms` and `max_ms`: a max far above p95 is a warm-up or a stall, not a
steady-state cost, and should be excluded before extrapolating. `models` stays empty
unless `record_model()` call sites are active for the backend in use.

### Enabling the console report

`--profile` is an `enroll.py` flag ("Print detailed latency and telemetry profiling
summary table upon completion"). It controls *printing only* — the JSON is written
regardless:

```bash
python enroll.py --input input/students.csv --output output/bundle --profile
```

At the end of the run:

```python
if args.profile and hasattr(orchestrator, "profiler"):
    print("\n" + orchestrator.profiler.format_markdown_table())
```

### Standalone benchmarks

- `benchmark_enrollment.py` — full batch throughput, stage latency, memory (via
  optional `psutil`) and DB ingestion, driving a real `EnrollmentOrchestrator`.
  Flags: `--input`, `--output`, `--db-url`.
- `benchmark_pipeline.py` — component-level suite that needs no cohort:
  `benchmark_faiss(num_vectors, dim=512, num_queries=100)` and
  `benchmark_models(config, iterations)`. Flags: `--quick` (5 iterations),
  `--iterations` (default 15), `--output` (default `./logs/benchmark_results/`).

Both set `OMP_NUM_THREADS` / `MKL_NUM_THREADS` / `OPENBLAS_NUM_THREADS` to `1` before
importing anything heavy, matching `enroll.py`, so their numbers are comparable to a
production run.

---

## 3. Capacity planning

```mermaid
flowchart LR
    N["cohort size"] --> T["time = N / 0.93 per sec"]
    T --> E1["360 students<br/>~6.5 min"]
    T --> E2["1,000 students<br/>~18 min"]
    T --> E3["10,000 students<br/>~3 hours"]
    E3 --> CAV["Assumes: same GPU,<br/>~45 variants/student,<br/>no contention,<br/>warm models"]

    style CAV fill:#fff3cd,stroke:#856404
```

Measured: `batch_duration_sec` **388.09** for 360 students → **0.93 students/sec**.
The quoted figure of **~3 hours per 10 000 students** follows directly.

Linear extrapolation from that single rate:

| Cohort | Projected time (at 0.93 students/sec) |
|---:|---|
| 360 | 388 s (measured) |
| 1 000 | ~18 min |
| 5 000 | ~1 h 30 m |
| 10 000 | **~3 h** (stated figure) |
| 40 000 | ~12 h |

**Assumptions — all of them.** Every row except the measured one is arithmetic, not
measurement.

1. **Linearity.** The dominant stage is per-variant GPU work, which is genuinely linear
   in student count. Fixed warm-up (~31.3 s first chunk plus a ~9.0 s first quality call)
   amortises away as cohorts grow, so large-cohort estimates are mildly *pessimistic*.
2. **Same variant yield.** 44.7 accepted variants/student at a 98.6% accept rate. A
   cohort with poorer source photos produces more rejections and more review-queue
   entries; wall clock per student barely moves (rejected candidates are still embedded)
   but *enrolled* students per hour drops.
3. **Same hardware.** This is a **6 GB laptop GPU**, thermally constrained and sharing
   the machine. It is not a server card. Datacentre GPUs with more VRAM and sustained
   power would change both the absolute rate and the batch-size behaviour in §4.6.
4. **Single process, no sharding.** Nothing here assumes multi-GPU or multi-host.
   Enrollment is embarrassingly parallel across disjoint student sets, so a second node
   should roughly halve wall clock — untested here.
5. **Enrollment is offline.** These are batch-window numbers, not a latency SLO. See
   [`08-operations.md`](08-operations.md) for scheduling.

---

## 4. Tuning levers, ranked by evidence

| # | Lever | Expected effect | Evidence | Risk |
|---|---|---|---|---|
| 1 | `models.recognizer` → `w600k_mbf.onnx` | Large cut to the 87.8% stage; ~27× less compute | Model sizes 166.3 MB vs 13.0 MB; stage is 87.8% of wall clock | **Accuracy loss**, unmeasured here. Changes every stored embedding → full re-enrollment |
| 2 | `cudnn_conv_algo_search: HEURISTIC` | Removes most of the 31.3 s first-chunk warm-up | max 31 306.8 ms vs 3784.4 ms mean, first chunk only | Slightly worse steady-state kernel choice; matters more for short runs |
| 3 | Fix static `{1,512}` recognizer output shape | Silences per-chunk `VerifyOutputSizes` warnings; *may* unblock optimisations | Warning fires on every one of 90 chunks | Requires re-exporting the ONNX graph; speedup unproven |
| 4 | Tier-1 `max_workers` | Bounded by construction — `tier1_augment` is 0.5% of wall clock | `ThreadPoolExecutor(max_workers=4)` in `pipeline/tier1_classical.py` | Oversubscription; must not exceed physical cores |
| 5 | `hnsw.efSearch`, `IndexHNSWSQ` | Query latency ↔ recall; ~75% memory reduction with SQ | Config `efSearch: 64`; `IndexHNSWSQ` in `edge/edge_compiler.py` | Recall loss — affects **edge matching accuracy**, not enrollment time |
| 6 | `pipeline.batch_chunk_size` | **None. Recommendation withdrawn.** | Sweep non-monotonic: 2→10.6 s, 4→28.4 s, 6→11.2 s, 8→51.7 s | Larger chunks risk GPU OOM on a 6 GB card |

### 4.1 Recognizer choice — the honest trade-off

`config/eap_config.yaml` sets:

```yaml
models:
  recognizer: "models/w600k_r50.onnx"
embedding:
  backend: "mobilefacenet"
```

**These two lines do not mean what they look like.** `embedding.backend` selects the
backend *class* — `MobileFaceNetBackend` in `pipeline/identity_validator.py`, chosen via
`create_embedding_backend()` — and that class then loads whatever `models.recognizer`
points at. What actually runs is **ResNet-50** (`w600k_r50.onnx`, 166.3 MB), not
MobileFaceNet (`w600k_mbf.onnx`, 13.0 MB). The config file now carries a comment saying
so. This is a genuinely misleading name and the single most likely thing for a new
operator to misread when reasoning about performance.

Is ResNet-50 wrong? No. Enrollment is **offline**: it runs in a batch window, not in the
attendance loop, and the embeddings it produces are the permanent identity record for
every student. Paying ~6 minutes instead of a fraction of that, once, for the more
accurate model is a defensible accuracy-first choice — and the edge path uses its own
lighter recognizer regardless (see
[`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md)).

Treat this as a **trade-off to evaluate, not a switch to flip.** Before changing it:
measure rank-1 accuracy on a held-out set under both weights (`verify_enrollment_rank1.py`,
`evaluate_real_photos_cosine.py`), and remember that embeddings from the two models are
not interchangeable — switching invalidates every stored vector and requires re-enrolling
the whole cohort.

### 4.2 cuDNN algorithm search

ORT's CUDA EP defaults to `cudnn_conv_algo_search: EXHAUSTIVE`. That is what produced the
31 306.8 ms first chunk against a 3784.4 ms mean. `HEURISTIC` picks algorithms
analytically instead of benchmarking them, and should cut most of that warm-up. On a
90-chunk run the saving is bounded by roughly 27 s of the 388 s total (~7%); on short or
repeated small runs it is proportionally much larger. Set it in the provider options where
`["CUDAExecutionProvider", "CPUExecutionProvider"]` is assembled in
`pipeline/identity_validator.py`.

### 4.3 Static output shape

The recognizer graph declares an output of `{1,512}` while accepting a **dynamic** input
batch. ORT therefore emits `VerifyOutputSizes` warnings on every chunk. Results are
correct — the warning is benign — but it (a) floods the logs, which hurts operability,
and (b) may prevent shape-dependent optimisations. Fixing it means re-exporting with a
symbolic batch dimension on the output. Treat the speedup as unproven and the log hygiene
as the certain benefit.

### 4.4 Tier-1 parallelism

`pipeline/tier1_classical.py` uses `ThreadPoolExecutor(max_workers=4)`. Threads are safe
here because the work is OpenCV and NumPy, both of which release the GIL for the duration
of their C routines. Two constraints:

- `enroll.py` sets `OMP_NUM_THREADS=1` (plus MKL / OpenBLAS / VECLIB / NUMEXPR) and
  `cv2.setNumThreads(1)` **before** any heavy import, deliberately, so per-library thread
  pools do not fight the chunk-level pool. Worker count should therefore not exceed
  physical cores — there is no intra-op threading left to absorb oversubscription.
- The ceiling is 0.5% of wall clock. Tuning this cannot matter until lever 1 lands.

### 4.5 FAISS parameters

`hnsw: { M: 32, efConstruction: 200, efSearch: 64 }`. `efSearch` is a **query-time**
recall/latency dial; it does not affect enrollment throughput at all, only edge matching.
`IndexHNSWSQ` (implemented in `edge/edge_compiler.py`, which trains its scalar quantizer
from the data before adding vectors) gives roughly **75% memory reduction** at some recall
cost — a deployment lever for memory-constrained edge nodes, not an enrollment speedup.
Details in [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md).

### 4.6 Batch chunk size — a withdrawn recommendation

Documented deliberately, as a worked example.

**The prediction.** `batch_chunk_size: 4` means each GPU call sees only ~180 crops.
Raising it should amortise kernel-launch and transfer overhead across more work. This was
written up as *"the single biggest win"* before anyone measured it.

**The measurement.**

| `batch_chunk_size` | Observed |
|---:|---:|
| 2 | 10.6 s |
| 4 | 28.4 s |
| 6 | 11.2 s |
| 8 | 51.7 s |

**The verdict.** Non-monotonic and noisy. There is no trend to tune along. The pattern is
consistent with GPU memory pressure on a 6141 MiB card — allocator churn and eviction
dominating any batching gain — rather than a smooth overhead-amortisation curve. The value
was **reverted to 4** and the recommendation **withdrawn**.

The lesson is not "batching doesn't help". It is that a confident, mechanically plausible
prediction about a system's dominant cost survived exactly one afternoon of measurement.
Measure first; ship the measurement, not the intuition.

### Decision tree

```mermaid
flowchart TD
    S["Enrollment too slow?"] --> P{"Ran with --profile?"}
    P -- No --> RUN["Run it. Read telemetry_profile.json.<br/>Sort stages by total_ms."]
    RUN --> P
    P -- Yes --> D{"Which stage dominates?"}

    D -- "gpu_batch_validate<br/>expected 87.8%" --> G{"Short run or long run?"}
    G -- "Short / many small runs" --> H2["Lever 2: cudnn_conv_algo_search HEURISTIC<br/>kills the 31.3 s warm-up"]
    G -- "Long batch run" --> ACC{"Can you accept<br/>an accuracy trade?"}
    ACC -- "No — accuracy-first,<br/>and it is offline anyway" --> KEEP["Keep w600k_r50.<br/>Accept ~6 min per 360.<br/>Plan the batch window."]
    ACC -- "Yes — then measure it" --> MBF["Lever 1: models.recognizer to w600k_mbf.onnx<br/>then re-verify rank-1<br/>then re-enroll whole cohort"]

    D -- "preprocess_quality" --> WARM{"mean much greater than p95?"}
    WARM -- Yes --> NOOP["Warm-up artefact — 9031.2 ms first call.<br/>Not a bottleneck."]
    WARM -- No --> Q["Investigate quality gates<br/>see 06-quality-and-validation.md"]

    D -- "tier1 / tier2 / subcenter" --> CEIL["Combined ceiling ~1.5%.<br/>Not worth tuning."]
    D -- "hub_db_write" --> DB["2.5%. See 08-operations.md."]

    CHUNK["Tempted by batch_chunk_size?"] --> NO["Do not. Measured non-monotonic:<br/>2/4/6/8 = 10.6/28.4/11.2/51.7 s.<br/>Reverted to 4."]
    classDef warn fill:#b3261e,stroke:#7f1d1d,color:#ffffff
    class NO warn
```

---

## 5. What is *not* a bottleneck: detector `input_size`

A tested and **rejected** hypothesis, recorded here so nobody re-opens it.

**The suspicion.** `pipeline/preprocessor.py` calls
`self._detector.prepare(ctx_id=ctx_id, input_size=(640, 640))` — required, because SCRFD
asserts if `input_size` is `None`. 640×640 looked like it might be downscaling classroom
frames enough to lose small, back-row faces.

**The experiment.** Detector swept over 640 / 1024 / 1280 / 1600 across 6 real classroom
photos:

| `input_size` | Faces detected | Additional faces ≥60 px | ms per image |
|---:|---:|---:|---:|
| 640 | 144 | **0** | 253 |
| 1024 | 148 | **0** | 82 |
| 1280 | 146 | **0** | 88 |
| 1600 | 148 | **0** | 118 |

**The result.** Detection count moved 144→148 — noise. **Zero** additional faces at or
above 60 px were found at *any* setting. The extra detections at higher settings are all
below the usable-pixel floor.

**Why.** The source frames are only **1600×1200**. Source image resolution is the binding
constraint, not detector configuration — you cannot resolve pixels that were never
captured. And separately: recognition crops are taken from the **full-resolution frame**,
not from the detector's downscaled working image, so detector scale does not limit
embedding quality either. The lever was never connected to the thing it was suspected of
limiting.

**Disposition.** 1024 is marginally better on face count and no slower on this sweep, so
it is a reasonable default. **It is not a fix.** If back-row faces are being missed, the
answer is a higher-resolution camera, not a config edit. See
[`06-quality-and-validation.md`](06-quality-and-validation.md).

---

## 6. Index scaling

```mermaid
flowchart TD
    V["vectors = students x 3"] --> M["memory ~ vectors x 512 x 4 bytes<br/>plus HNSW graph"]
    M --> S1["337 students<br/>1011 vectors, ~2.35 MB"]
    M --> S2["10,000 students<br/>30,000 vectors, ~60 MB + graph"]
    V --> Q["search cost ~ O(log N)<br/>tuned by efSearch"]
    S2 --> OPT{"memory constrained?"}
    OPT -->|yes| SQ["IndexHNSWSQ 8-bit<br/>~75% reduction"]
    OPT -->|no| FL["IndexHNSWFlat"]

    style FL fill:#d4edda,stroke:#155724
```

The produced bundle: **1011 vectors × 512 dims**, `IndexHNSWFlat` with **M=32,
efConstruction=200, efSearch=64**, index file **≈2.35 MB**. The vector count exceeds the
337 enrolled students because sub-centers are enabled (`sub_center.enabled: true`,
`k: 3`) — see [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md).

HNSW search is **O(log N)** in the number of indexed vectors, versus O(N) for a flat scan.
At 1011 vectors this is irrelevant — a brute-force `IndexFlatIP` would be fine. It matters
at university scale.

**Extrapolation — stated as such.** Assuming the same 3 sub-centers per student, fp32
storage, and that index size scales approximately linearly with vector count (the raw
vectors dominate; HNSW's graph links add a roughly constant per-vector overhead at fixed
M=32):

| Students | Vectors (×3) | Projected index size | Search cost relative to 1011 |
|---:|---:|---:|---|
| 337 (measured) | 1 011 | **≈2.35 MB** | 1× |
| 5 000 | 15 000 | ~35 MB | ~1.4× hops (log-scaled) |
| 20 000 | 60 000 | ~140 MB | ~1.6× hops |
| 50 000 | 150 000 | ~350 MB | ~1.7× hops |

Only the first row is measured. The rest is linear projection from it and should be
confirmed with `benchmark_pipeline.py`, whose
`benchmark_faiss(num_vectors, dim=512, num_queries=100)` builds and queries an index at
any size you name — no cohort required.

Two practical consequences at scale:

- **Memory, not latency, is the constraint on edge nodes.** Log-N search stays cheap; a
  few hundred MB of fp32 vectors does not fit comfortably everywhere. `IndexHNSWSQ`
  (lever 5) trades ~75% of that memory for some recall.
- **Index build time grows with `efConstruction`**, a one-off cost paid by
  `compile_edge.py`, not by the attendance path. It is not part of the 388 s enrollment
  figure above.

---

## 7. Summary

- One stage, `gpu_batch_validate`, is 87.8% of wall clock. Everything else is rounding.
- The cause is ~16 000 ResNet-50 forward passes — ~45 candidate variants per student
  across 360 students — through a 166.3 MB model on a 6 GB laptop GPU.
- 0.93 students/sec, ~3 hours per 10 000 students, on this hardware, with linearity
  assumed.
- The highest-leverage change is the recognizer, and it is an accuracy decision as much
  as a performance one. Measure rank-1 before and after.
- `batch_chunk_size` and detector `input_size` were both investigated and both rejected
  on measurement. Neither should be re-litigated without new data.
