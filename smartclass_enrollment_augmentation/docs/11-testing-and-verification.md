# 11 — Testing and Verification

**SmartClass EAP** — testing strategy, verification methodology, and measured results.

Related: [`02-enrollment-pipeline.md`](02-enrollment-pipeline.md) · [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md) · [`06-quality-and-validation.md`](06-quality-and-validation.md) · [`07-edge-deployment.md`](07-edge-deployment.md) · [`09-performance.md`](09-performance.md)

---

## 1. Summary

| Dimension | Status |
| --- | --- |
| Unit + integration suite | **277 passed, 1 skipped** |
| Lint (`ruff`) | clean |
| Docker end-to-end enrollment | exit 0, 6m10s, `degraded_stages: []`, `fully_activated: true` |
| Bundle equivalence (enrollment vs Hub recompile) | **IDENTICAL** — 337/337 within 1e-5 |
| Rank-1 self-recognition control | **337/337 = 100.00%** |
| Real classroom evaluation | 32/342 faces (9.4%) at cosine ≥ 0.48 |

The suite is only half the story. The other half is a set of **empirical verification tools that inspect the deployed artifact** — the compiled FAISS bundle and the live database — rather than the code that produced it. Sections 3–5 explain why that separation exists.

---

## 2. Test suite map

All tests live under `tests/`, driven by `pytest.ini`:

```ini
[pytest]
pythonpath = .
markers =
    integration: marks tests as integration tests (require models and data)
    slow: marks tests as slow (skip with -m "not slow")
testpaths = tests
asyncio_mode = auto
asyncio_default_fixture_loop_scope = function
```

`tests/conftest.py` supplies session-scoped, seeded, **PII-free** fixtures — `synthetic_face_112` (RandomState(42)), `synthetic_face_64` (RandomState(7)), and `tmp_config`, a minimal config whose model paths deliberately point at non-existent files so lazily-loading components fail gracefully instead of at import time.

### 2.1 By concern

| Concern | File | What it covers |
| --- | --- | --- |
| **Augmentation — Tier 1** | `tests/test_tier1.py` | Variant count, unique names, shape/dtype/range, per-transform semantics (`test_flip_horizontal_is_mirror`, `test_grayscale_has_equal_channels`, `test_gaussian_blur_reduces_variance`), seed reproducibility, input validation, and `TestAdvertisedVariantCount::test_declared_count_matches_op_table` — the advertised count must equal the op table. |
| **Augmentation — Tier 2** | `tests/test_tier2.py` | Illumination gradients, occlusion quadrants, distance blur, and `test_minimum_variants_without_mediapipe` — degraded-MediaPipe behaviour. |
| **Augmentation — smoke** | `tests/test_tiers.py` | Standalone `main()` smoke script over a synthetic face; collects no pytest tests. |
| **Aggregation** | `tests/test_aggregator.py` | `TestAddStudent`, `TestStudentMap`, `TestBundleSave` — dimension rejection, `test_faiss_index_searchable`, `test_manifest_has_checksums`, `test_final_embedding_is_normalized`. |
| **Aggregation weights** | `tests/test_aggregator_weights.py` | Default vs external weighting, four fallback paths (`test_invalid_length_fallback`, `test_zero_sum_fallback`, `test_negative_weights_fallback`, `test_none_weights_default`), weight diagnostics. |
| **Sub-center aggregation** | `tests/test_subcenter_aggregator_bounds.py` | Spherical k-means on degenerate, collinear, and collapsing inputs. |
| **Indexing / bundles** | `tests/test_compile_edge.py`, `tests/test_manifest_index_type.py`, `tests/test_bundle_migration.py`, `tests/test_build_manifests.py` | Flat and HNSW compilation; v1/v2 manifests reporting the *actual* index type; `test_manifest_matches_index_on_disk`; legacy dict/list → envelope migration. |
| **Edge / Hub fixes** | `tests/test_edge_hub_fixes.py` | Largest file. `TestBuildIndex` (HNSW-SQ8, HNSW-Flat default, Flat fallback), `TestManifestRecordsIndex`, `TestDriftHealerTargetsRowsById`, `TestCandidateStabilityBuffer`, `TestEdgeBundleServer` (checksum headers, `test_verify_detects_corruption`, `test_rejects_traversal_and_malformed_ids`), `TestSubCenterAggregation`. |
| **Edge schema compat** | `tests/test_edge_schema_compat.py` | v1 `embedding_idx` vs v2 `embedding_indices` reverse maps; required-field and import contracts. |
| **Edge P2 components** | `tests/test_p2_components.py` | GhostFaceNet registry + backbone, extreme-pose PnP fallback, neural adapter passthrough and torch training, `test_lru_subcenter_pool_stability_gating`, `test_lru_eviction`. |
| **Database** | `tests/test_database_manager.py` | Engine init, `test_upsert_student_hierarchy`, `test_add_face_embeddings`. |
| **Drift healing** | `tests/test_drift_healer.py` | Healthy vs drifted students, `test_skips_students_with_few_embeddings`, eps/min-samples sensitivity, report generation. |
| **Quality gates** | `tests/test_quality_gates_wiring.py` | `TestResolutionIsFaceAware` (7 cases incl. `test_measured_ratio_overrides_frame_size`, `test_large_frame_small_face_rejects`), `TestLightingGate`, `TestWorstStatus::test_source_gate_can_escalate_a_passing_face`. |
| **Identity validation** | `tests/test_identity_validator.py`, `tests/test_identity_validator_backends.py` | L2-normalisation, threshold boundary, batch accept/reject split; backend registry (MobileFaceNet, AdaFace, MagFace), ABC contract, signature stability. |
| **Orchestrator resilience** | `tests/test_orchestrator_resiliency.py` | Manual-review CSV, DB resiliency, checkpoint recovery, and the three queue paths — `test_detection_failure_is_queued_for_review`, `test_quality_rejection_is_queued_for_review`, `test_unexpected_error_is_queued_for_review` — plus `test_every_failed_student_appears_exactly_once`. |
| **Stage activation** | `tests/test_stage_activation.py` | `TestDegradedStages`, `TestValidateStageActivation` (`test_raises_when_stage_degraded`, `test_error_message_is_actionable`, `test_allow_degraded_permits_run`), `TestProvenance` (degraded stages, thin enrollments, models and thresholds). |
| **Audit pseudonymisation** | `tests/test_audit_pseudonymization.py` | HMAC keying, key separation, env-var key loading, SHA-256 fallback, and `test_raw_id_never_appears_in_log`. |
| **Partial-bundle invariant** | `tests/test_partial_bundle_invariant.py` | Incremental runs must make an explicit deployability decision; partial output quarantined to a subdirectory with a marker file and a not-deployable manifest flag. |
| **Config** | `tests/test_config_loader.py`, `tests/test_utils.py` | Defaults, range validation, deep-merge; audit logger no-PII assertions; checkpoint manager round-trip. |
| **Integration** | `tests/test_integration.py` | Skipped wholesale when FAISS is absent. Edge-node contract, bundle completeness, sequential student-map keys, HTML report, CSV parsing. |
| **Robustness** | `tests/test_robustness_degradations.py` | Blur / brightness / noise degradation against the real SCRFD detector; `pytest.skip` when `models/scrfd_2.5g_bnkps.onnx` is absent — this is the suite's **1 skipped** test. |
| **Tooling** | `tests/test_validate_photos.py`, `tests/test_migrate_student_map.py`, `tests/test_download_models.py` | CLI wrappers, CSV/HTML writers, dry-run vs execute migration, download fallbacks. |

### 2.2 Coverage map

```mermaid
graph TD
    A["Empirical verification<br/>(deployed artifact)"] --> A1["bundle equivalence<br/>rank-1 control<br/>real-photo cosine"]
    B["Docker E2E<br/>360 students, exit 0"]
    C["Integration<br/>test_integration.py<br/>test_robustness_degradations.py"]
    D["Component<br/>aggregator · compile_edge · drift_healer<br/>orchestrator_resiliency · edge_hub_fixes"]
    E["Unit<br/>tier1 · tier2 · quality_gates_wiring<br/>config_loader · utils · schema_compat"]
    E --> D --> C --> B --> A

    style A fill:#7b2d26,color:#fff
    style B fill:#8a5a1e,color:#fff
    style C fill:#1e5a5a,color:#fff
    style D fill:#274b8a,color:#fff
    style E fill:#3a3a4a,color:#fff
```

The pyramid is wide at the base and narrow at the top by count, but **confidence flows the other way**: the top two layers are the only ones that can falsify a claim about the system as deployed.

---

## 3. Testing philosophy: a passing test can coexist with a broken system

```mermaid
flowchart TD
    subgraph CASES["Four real cases"]
        C1["1. Equivalence test fed both<br/>paths the SAME row order"]
        C2["2. A raising gate turned a<br/>valid photo into REJECT"]
        C3["3. Resolution rule rejected<br/>100% of a real cohort"]
        C4["4. MediaPipe silently off,<br/>run still exited 0"]
    end
    C1 --> L["Green suite,<br/>broken system"]
    C2 --> L
    C3 --> L
    C4 --> L
    L --> R["Test the PROPERTY,<br/>not the convenient code path"]
    R --> R1["order invariance,<br/>not 'same function called'"]
    R --> R2["real cohort fixtures,<br/>not only synthetic"]
    R --> R3["assert on the deployed<br/>artifact, not just the code"]

    style L fill:#f8d7da,stroke:#721c24
    style R fill:#d4edda,stroke:#155724
```

This is the spine of the document. Four incidents in this codebase produced green suites and broken behaviour. Each taught a distinct lesson.

### Case 1 — The equivalence test that passed while reality diverged

`tests/test_edge_hub_fixes.py::TestSubCenterAggregation::test_matches_enrollment_aggregator_exactly` asserted that the sub-centers produced by `compile_edge` equalled those produced by the enrollment aggregator. It passed.

It proved nothing. The test fed both paths **the same rows in the same order**, so all it established was that the two call sites invoked the same function. Production never satisfies that premise:

- **Enrollment** clusters embeddings in *variant-generation order*.
- **The Hub** returns rows ordered by `FaceEmbedding.id`, a `uuid4` — effectively random with respect to generation order.

Comparing the two *actual bundles* built from the live database returned **DIVERGENT**, with per-sub-center cosines spread across **0.61–0.99**. Spherical k-means seeded by input order is not order-invariant, and nothing in the suite had asked it to be.

> **Lesson.** Test the *property that matters* — here, order invariance — not the code path you happen to have wired up. An equivalence test that controls away the variable which differs in production is a tautology in test clothing.

The fix made the aggregation order-invariant; verification became two things, not one: an order-invariance property test (20 random permutations, minimum best-match cosine **0.99999994**) and a bundle-vs-bundle comparison against the live DB (now **IDENTICAL**, max absolute element difference **7.451e-08**).

### Case 2 — The gate that failed safe, in the wrong direction

A quality gate that itself raised an exception was converting a perfectly valid photo into a **REJECT**. The tempting fix — relax the test until it stops complaining — would have encoded the bug.

The correct fix changed the semantics: a gate that cannot execute now records **`SKIPPED`** and defers to the preprocessor. A broken gate is an *infrastructure fault*, not evidence about the photo. `tests/test_quality_gates_wiring.py::TestWorstStatus` pins the resulting severity ordering, including `test_source_gate_can_escalate_a_passing_face`.

> **Lesson.** When a test fails, ask which of the two — code or test — encodes the wrong belief. Failure modes need a direction: *unknown* is not *bad*.

### Case 3 — A cohort-wide rejection hidden behind a plausible rule

A resolution gate assumed the face should fill at least **15%** of the frame. That is a reasonable-sounding heuristic and it passed every synthetic fixture. Against a real cohort of **476×476 ID portraits** it rejected **100% of them** — the crop is tight, the frame is small, and the ratio rule simply did not describe the data.

The gate is now face-aware and measures the face against the recognizer's input size, which is what actually constrains recognition. See `TestResolutionIsFaceAware`, especially `test_cropped_portrait_passes`, `test_measured_ratio_overrides_frame_size`, and `test_large_frame_small_face_rejects`.

> **Lesson.** Synthetic fixtures validate logic; only real data validates *assumptions*. A rule that rejects a whole cohort is a hypothesis about the world, and it was wrong.

### Case 4 — Silent stage degradation

Inside Docker, MediaPipe failed to load because `libGLESv2.so.2` was missing from the image. The landmarker was optional, so the pipeline caught the error and continued — silently disabling **Tier-2 augmentation** and the **quality guardrail** that depends on landmarks. The run reported *success*. The only visible symptom was that variants per student fell from **44.7 to roughly 21**, a number nobody was watching.

This motivated the fail-loud gate `Orchestrator.validate_stage_activation` (`pipeline/orchestrator.py:543`) and the `degraded_stages` / `fully_activated` provenance fields now asserted by `tests/test_stage_activation.py`.

> **Lesson.** A component that degrades quietly is worse than one that crashes. Every optional stage must declare whether it was *requested* and whether it *activated*; a requested-but-inactive stage aborts the run unless explicitly permitted via `allow_degraded`.

---

## 4. Verification tooling

Two scripts operate on the **compiled bundle**, not the source tree. They are complementary, and the distinction between them is the point.

### 4.1 `verify_enrollment_rank1.py` — the control

Re-embeds every student's **original enrollment portrait** with SCRFD-10G + `w600k_r50`, then searches the compiled FAISS index for the top-1 neighbour and checks whether it maps back to that student.

> *"This isolates enrollment quality from classroom capture quality — if these portraits resolve to the right student at high cosine, the bundle is sound and any real-world shortfall is a capture problem, not an enrollment one."*

It is deliberately the **easy** case: same source image, same detector family, no distance, no motion, no recompression. A failure here means the bundle is broken. A success here says nothing whatsoever about classroom performance — which is exactly what makes it a control.

### 4.2 `evaluate_real_photos_cosine.py` — the field measurement

Runs the same detector and recognizer over real classroom photographs, searches the same index, and reports **raw cosine similarity** — plus a breakdown by **face pixel size** (`min(width, height)` of the detected box) and acceptance counts at gates `0.20, 0.28, 0.35, 0.40, 0.45, 0.48, 0.55`, with `0.48` marked as the enrollment pipeline's own identity floor. Full per-face rows are written to `logs/real_photo_cosine_evaluation.json`.

### 4.3 What each one measures

```mermaid
graph LR
    subgraph CTRL["verify_enrollment_rank1.py — CONTROL"]
        C1["Original enrollment portrait"] --> C2["SCRFD-10G + w600k_r50"] --> C3["FAISS top-1"] --> C4["Same student?<br/>337/337 = 100%<br/>mean cos 0.9449"]
    end
    subgraph FIELD["evaluate_real_photos_cosine.py — FIELD"]
        F1["Classroom photo<br/>WhatsApp-recompressed"] --> F2["SCRFD-10G + w600k_r50"] --> F3["FAISS top-1"] --> F4["Raw cosine by face px<br/>mean 0.2483<br/>9.4% at >=0.48"]
    end
    C4 -.->|"isolates"| X["Difference is<br/>CAPTURE quality,<br/>not enrollment quality"]
    F4 -.->|"isolates"| X

    style CTRL fill:#1e4d2b,color:#fff
    style FIELD fill:#5a1e1e,color:#fff
    style X fill:#8a5a1e,color:#fff
```

Identical index, identical models, identical search. The only variable is the **input image**. That is why the pair, run together, attributes the gap to capture rather than to enrollment.

---

## 5. The measurement bug the cosine tool exists to correct

```mermaid
flowchart TD
    CALL["getattr(res, 'score',<br/>getattr(res, 'confidence', 0.0))"] --> MISS{"does .score exist?"}
    MISS -->|no| FALL["silently falls back<br/>to .confidence"]
    FALL --> FORM["confidence = 1 / (1 + (1 - cos))"]
    FORM --> MAP["cos 0.00 -> 0.500<br/>cos 0.18 -> 0.550<br/>cos 0.48 -> 0.658<br/>cos 1.00 -> 1.000"]
    MAP --> GATE["'strict 0.55' gate<br/>is really cos >= 0.182"]
    GATE --> SYM["Signature in the data:<br/>every miss in [0.50, 0.55)<br/>max exactly 0.550"]
    SYM --> RES["Reported 57.9% recognised.<br/>True figure at cos 0.48: 9.4%"]

    style FALL fill:#f8d7da,stroke:#721c24
    style RES fill:#f8d7da,stroke:#721c24
```

A missing attribute became a *different metric* with no error. The compressed remap is monotonic, so
the ranking looked plausible; only the absolute threshold was meaningless.

An older script, `test_photos_testing_real.py`, reported **198/342 faces "recognized (57.9%)"** at what it declared a strict threshold:

```python
# Strict Threshold: >= 0.55 required for Green match, < 0.55 marked RED NOT FOUND
STRICT_SCORE_THRESHOLD = 0.55
...
score = float(getattr(res, "score", getattr(res, "confidence", 0.0)))
```

`SearchResult` has **no `score` attribute**. The nested `getattr` silently fell back to `res.confidence`:

```
confidence = 1 / (1 + (1 - cosine))
```

That is monotonic but **heavily compressed**: cosine `0.0 → 0.500`, cosine `1.0 → 1.000`. The entire cosine range is squeezed into the confidence interval `[0.5, 1.0]`. Inverting the "0.55" gate:

```
0.55 = 1 / (1 + (1 - c))   ⇒   c ≈ 0.182
```

So the "strict 0.55 threshold" was really **cosine ≥ 0.182** — close to the noise floor for ArcFace-family embeddings, and far below the pipeline's own **0.48** identity threshold. The headline 57.9% was measuring almost nothing.

**The bug's signature was visible in the data itself.** Every reported "miss" landed inside `[0.50, 0.55)` with a maximum of exactly **0.550**, and every "hit" began at exactly **0.550**. A genuine cosine distribution does not have a hard floor at 0.500 or pile up precisely at the threshold — that clustering is the fingerprint of a remapped metric, and it was on screen the whole time.

> **Lesson.** A silent `getattr` fallback turned a *missing attribute* into a *different metric*, with no error and no warning. Defaulting is a decision; when the default is a different quantity rather than a safe zero, the number that comes out is not wrong so much as meaningless. Prefer explicit attribute access that raises, and sanity-check the *shape* of a metric's distribution, not only its mean.

---

## 6. Running the tests

Run from the repository root.

```bash
# Full suite
pytest

# Full suite, verbose, with a short failure summary
pytest -v -ra

# Skip slow tests
pytest -m "not slow"

# Integration tests only (needs models and data present)
pytest -m integration

# A single file
pytest tests/test_edge_hub_fixes.py

# A single class or test
pytest tests/test_stage_activation.py::TestValidateStageActivation
pytest tests/test_quality_gates_wiring.py::TestResolutionIsFaceAware::test_cropped_portrait_passes

# Lint
ruff check .
ruff format --check .
```

`ruff.toml` selects `E`, `F`, `W` and ignores `E501, E402, E741, E702, F841, W293` — the `E402` exemption matters because the verification scripts must patch `sys.path` and (on Windows) register the Torch DLL directory before importing `faiss` and `insightface`.

### Docker end-to-end

The `enrollment` service in `docker-compose.yml` runs the real pipeline:

```yaml
command: ["enroll.py", "--input", "/input/students_test.csv",
          "--output", "/output/faiss_bundle", "--gpu"]
```

```bash
docker compose build enrollment
docker compose run --rm enrollment
docker compose logs enrollment | tail -50
```

This is the only check that exercises the container's own library set — the layer where Case 4's missing `libGLESv2.so.2` lived.

### Empirical verification

```bash
python verify_enrollment_rank1.py
python evaluate_real_photos_cosine.py   # writes logs/real_photo_cosine_evaluation.json
```

---

## 7. The verification chain

```mermaid
flowchart TD
    U["Unit tests<br/>tier1 · tier2 · quality gates · config"] --> I["Integration tests<br/>test_integration.py · robustness"]
    I --> D["Docker E2E<br/>360 students, exit 0, 6m10s<br/>337 enrolled · 23 queued · 0 other failures<br/>degraded_stages: [] · fully_activated: true"]
    D --> BI["Bundle integrity<br/>manifest index_type = IndexHNSWFlat<br/>matches class FAISS reads back<br/>1011 vectors = 337 x 3"]
    BI --> BE["Bundle equivalence<br/>enrollment vs Hub recompile<br/>337/337 within 1e-5 -> IDENTICAL"]
    BE --> OI["Order invariance<br/>20 random permutations<br/>min best-match cosine 0.99999994"]
    OI --> R1["Rank-1 control<br/>verify_enrollment_rank1.py<br/>337/337 = 100.00%"]
    R1 --> RP["Real-photo evaluation<br/>evaluate_real_photos_cosine.py<br/>342 faces, mean cosine 0.2483"]
    RP --> C["Conclusion:<br/>enrollment sound;<br/>shortfall is capture-side"]

    style D fill:#8a5a1e,color:#fff
    style BE fill:#274b8a,color:#fff
    style R1 fill:#1e4d2b,color:#fff
    style RP fill:#5a1e1e,color:#fff
    style C fill:#7b2d26,color:#fff
```

Each link narrows the space of possible explanations. Green unit tests do not survive as evidence past the Docker step; a green Docker run does not survive past bundle equivalence; and neither says anything about field accuracy until the rank-1 control has removed enrollment quality from the list of suspects.

---

## 8. Results

### 8.1 Suite and lint

| Check | Result |
| --- | --- |
| `pytest` | **277 passed, 1 skipped** |
| Skipped test | `tests/test_robustness_degradations.py::test_robustness` — skips when `models/scrfd_2.5g_bnkps.onnx` is absent |
| `ruff` | clean |

### 8.2 Docker end-to-end acceptance

| Metric | Value |
| --- | --- |
| Students in manifest | 360 |
| Enrolled | 337 |
| Queued for manual review | 23 |
| Other failures | 0 |
| Exit code | 0 |
| Wall clock | 6m10s |
| `degraded_stages` | `[]` |
| `fully_activated` | `true` |

Every one of the 360 students is accounted for exactly once — 337 + 23 + 0 — which is the invariant pinned by `test_every_failed_student_appears_exactly_once`.

### 8.3 Bundle integrity and equivalence

| Check | Result |
| --- | --- |
| Manifest `index_type` | `IndexHNSWFlat`, matching the class FAISS reads back from disk |
| Vector count | **1011 = 337 × 3** (three sub-centers per student) |
| Enrollment vs Hub recompile | **337/337 within 1e-5 → IDENTICAL** |
| Max absolute element difference | **7.451e-08** |
| Before the order-invariance fix | **DIVERGENT**, per-sub-center cosines **0.61–0.99** |
| Order invariance | 20 random permutations, **minimum best-match cosine 0.99999994** |

See [`04-embeddings-and-indexing.md`](04-embeddings-and-indexing.md) for the sub-center construction and [`07-edge-deployment.md`](07-edge-deployment.md) for the bundle format.

### 8.4 Rank-1 control — `verify_enrollment_rank1.py`

| Metric | Value |
| --- | --- |
| Rank-1 accuracy | **337/337 = 100.00%** |
| Mean top-1 cosine | **0.9449** |
| p05 top-1 cosine | 0.9228 |
| Min top-1 cosine | 0.8995 |
| Above the 0.48 identity gate | **100%** |
| Regression vs pre-init-change baseline | none (previously mean 0.9455, min 0.8951) |

**The enrolled bundle is sound.** Enrollment quality is eliminated as an explanation for anything measured below.

### 8.5 Real classroom evaluation — `evaluate_real_photos_cosine.py`

342 detected faces across 20 photographs.

| Metric | Value |
| --- | --- |
| Mean top-1 cosine | **0.2483** |
| Median (p50) | 0.1998 |
| p95 | 0.5591 |
| Faces at cosine ≥ 0.48 | **32/342 (9.4%)** |

By face size:

| Face size | Faces | Mean cosine | ≥ 0.48 |
| --- | ---: | ---: | ---: |
| < 40 px | 150 | 0.161 | **0.0%** |
| 40–60 px | 159 | 0.277 | 6.9% |
| 60–80 px | 30 | 0.505 | 63.3% |
| > 120 px | 2 | 0.652 | 100.0% |

**90% of detected faces are under 60 px.** Match quality is dominated by face pixel size, not by anything in the enrollment path — the < 40 px bucket does not produce a single usable match, while every face over 120 px matches.

The source photographs are additionally **WhatsApp-recompressed**: 0.79–1.92 MP, **0.87–2.04 bits/pixel**, EXIF **fully stripped**. The pipeline has therefore never seen the camera's real output. Any capture-side remediation — resolution, framing, distance, and an un-recompressed transport path — is upstream of the recognizer; see [`06-quality-and-validation.md`](06-quality-and-validation.md) and [`09-performance.md`](09-performance.md).

### 8.6 Lifecycle and live-database integrity

Verified against the live database, not fixtures:

| Operation | Result |
| --- | --- |
| Move student | 47 embeddings retained |
| Soft delete | 47 deactivated |
| Reactivate | 47 restored (previously 995) |
| Hard delete | 0 orphans |

| Live DB metric | Value |
| --- | --- |
| Students | 337 |
| Orphan embeddings | 0 |
| Active rows per student | 45.7 |

---

## 9. What this means

1. **The enrollment pipeline is verified end to end.** 277 tests, a clean Docker run with no degraded stages, a bundle that is comparable to within 7.451e-08 across two independent build paths, and a 100% rank-1 control. See [`02-enrollment-pipeline.md`](02-enrollment-pipeline.md).
2. **The remaining accuracy gap is capture-side.** The control and the field measurement share an index, models, and search path; the only variable is the image. 90% of classroom faces are under 60 px, and under 40 px nothing matches.
3. **Green is not evidence on its own.** Cases 1–4 each produced a passing suite alongside a broken system. The tools in Section 4 exist because assertions about code are not assertions about the deployed artifact.
