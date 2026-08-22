# SmartClass EAP — Lifecycle, Pipeline & Data Audit

**Scope:** student lifecycle operations (add / move / delete / reactivate), database integrity, variant generation, image resolution & filters, bottlenecks
**Date:** 2026-08-22
**Method:** every operation exercised against the **live** `eap-hub-db` Postgres and the running Docker stack — not read-only code review
**Status:** 277 tests passing, ruff clean, all defects fixed and verified. The two open design decisions have now been implemented (§2, §3).

---

## 0. Summary

| Area | Verdict |
|---|---|
| Move student | ✅ Works |
| Soft delete | ✅ Works |
| Reactivate student | 🔴 Was corrupt → **fixed & verified** |
| Hard delete | 🔴 Was completely broken → **fixed & verified** |
| Incremental add (new students after build) | 🔴 Was broken → **fixed & verified** (§2) |
| Bundle production consistency | 🔴 Was divergent → **unified & verified identical** (§3) |
| Variant generation | ✅ Works; 2 reporting defects fixed |
| Image resolution / filters | ⚠️ Source photos are WhatsApp-degraded — biggest free win available |
| Database schema & integrity | ✅ Sound after fixes; 0 orphan rows |

---

## 1. Defects found and fixed

### 🔴 L-1 — `reactivate_student` resurrected embeddings it never deactivated

**Test performed on live DB, student `231FA18001`:**

```
delete_student     → embeddings_deactivated = 47
reactivate_student → embeddings_reactivated = 995     ← wrong
```

`reactivate_student` ran an unfiltered `UPDATE face_embedding SET is_active=True WHERE student_id=...`. It therefore resurrected **every row ever deactivated** for that student, including:

- 948 stale duplicates superseded by later enrollment runs
- **any rows the drift healer had deliberately removed as outliers**
- any rows evicted from an LRU pool slot

That last point is the serious one: reactivating a student **silently undoes drift healing** and pushes vectors that were identified as corrupt back into the next edge bundle. The student went from 47 legitimate embeddings to 995.

**Fix.** Added a `deactivation_reason` column (`student_deactivated` / `superseded` / `drift_healed` / `slot_evicted`), stamped on every deactivation path. `reactivate_student` now restores only rows marked `student_deactivated`.

**Verified after fix:**
```
delete_student     → embeddings_deactivated = 47
reactivate_student → embeddings_reactivated = 47     ← correct
```

### 🔴 L-2 — `hard_delete_student` never worked at all

```
psycopg2.errors.NotNullViolation: null value in column "student_id"
of relation "face_embedding" violates not-null constraint
```

The database FK is correctly declared `ON DELETE CASCADE` (verified: `confdeltype = 'c'`). But the ORM relationship had neither `passive_deletes=True` nor a delete cascade, so SQLAlchemy's default de-association ran **first** and issued `UPDATE face_embedding SET student_id = NULL` — which the NOT NULL constraint rejects. Every hard delete failed.

**Fix.** `cascade="all, delete"` + `passive_deletes=True` on `Student.embeddings`, deferring removal to the database.

**Verified:** both test students hard-deleted; `students = 337`, `orphan_embeddings = 0`, `TEST900x_rows = 0`.

### 🟡 L-3 — Tier-1 misreported its own variant count

Startup logged a hardcoded `"Tier1Augmentor initialized: 17 variants"` while the op table actually builds **21**. The literal had drifted as variants were added.

**Fix.** Count derives from a canonical `_OP_NAMES` table; added a test asserting the advertised count equals what `augment()` actually emits.

### 🟡 L-4 — A systematically failing variant was invisible

Failed Tier-1 variants were logged at `DEBUG`. At the default `INFO` level, an augmentation failing for *every* student would silently shrink the set while the run still reported success — the same silent-degradation pattern as the MediaPipe defect. Now logged at `WARNING`.

### 🟡 L-5 — `albumentations` phones home on import

Visible in a live run: `check_version.py ... UserWarning: Error fetching version info The read operation timed out`. In an airgapped or firewalled deployment this blocks every run before work starts. Set `NO_ALBUMENTATIONS_UPDATE=1` in all three Dockerfiles.

---

## 2. ✅ RESOLVED — Incremental enrollment can no longer produce a deployable bundle

**This was the most dangerous issue in this report. It is now fixed.** The original finding is kept below for the record, followed by what was implemented.

**Test:** hub already had 337 students. Ran incremental enrollment with 2 new students:

```
docker compose run --rm enrollment enroll.py --mode incremental \
    --input /input/_incr_test.csv --output /output/incr_test --gpu

FAISS bundle (schema v2) saved: 2 students x 3 sub-centers = 6 vectors
[EAP] FAISS bundle ready at : /output/incr_test
```

**The bundle contains 2 students. Not 339.**

The database is correct — dual-write appended, and `SELECT count(*) FROM student` returned 339. But `enroll_batch` rebuilds the FAISS bundle from `self.aggregator`, which in a fresh process holds **only the newly processed students**. Nothing loads the existing cohort from the hub or the previous bundle.

**Consequence:** an operator who adds 5 new students and deploys `--output` **wipes recognition for the entire cohort**. The closing line "FAISS bundle ready at" actively invites exactly that.

**A workaround exists but is undocumented and not the default.** `compile_edge.py` reads the hub, so it recovers everyone:

```
[INFO] Found 339 active students for 'ALL'
[INFO] FAISS index built: 339 vectors for 339 students (IndexHNSWFlat)
```

**Three options — your call:**

| Option | What it means |
|---|---|
| **A. Make incremental load the existing bundle first** | Aggregator seeds from the prior bundle, then appends. Bundle is always complete. Most intuitive, most code. |
| **B. Make `--compile-edge` mandatory for incremental** | Refuse to write `--output` in incremental mode; force the hub-backed compile. Smallest change, honest, but changes the CLI contract. |
| **C. Keep behaviour, fix only the messaging** | Rename the output to `partial_bundle/` and warn loudly. Cheapest; still leaves a foot-gun. |

**Option B was implemented**, on the reasoning that the hub is already the source of
truth and option A duplicates that role.

The invariant is now self-enforcing rather than documented:

- Incremental output is quarantined in `partial_bundle/`, stamped with an
  `INCOMPLETE_DO_NOT_DEPLOY.txt` marker and top-level `"partial": true` /
  `"deployable": false` manifest flags. Those flags sit at the manifest root
  deliberately, so a consumer trips over them without needing to know the
  provenance schema.
- `enroll.py` no longer prints "FAISS bundle ready at" for incremental runs. It
  states plainly that the output is not deployable and names the recovery command.
- `--mode incremental` now **refuses to run** unless the operator explicitly
  chooses `--compile-edge` or `--no-compile-edge`. A hard `parser.error` was
  preferred over silently auto-enabling compile-edge, which would fail late and
  confusingly when `DATABASE_URL` or `--target` is missing.

**Verified in Docker:**

```
$ enroll.py --mode incremental --input ... --output ...
enroll.py: error: --mode incremental never produces a deployable edge bundle: its
output contains ONLY the newly-added students, so deploying it would erase
recognition for every already-enrolled student.
  Choose one explicitly:
    --compile-edge --target <YEAR/BRANCH/SECTION>   ...
    --no-compile-edge                               ...
(exit 2)
```

And the safe path end to end:

```
[EAP] This output is NOT deployable — it omits every previously enrolled student.
[EAP] Compiling edge bundle for 'ALL' -> /output/faiss_bundle/edge_ALL
[INFO] Embedding aggregation mode: sub-center
[INFO] FAISS index built: 1011 vectors for 337 students (IndexHNSWFlat)
```

`partial_bundle/` manifest: `partial: True`, `deployable: False`.
`edge_ALL/` manifest: `aggregation_mode: sub-center`, 337 students, 1011 vectors, no partial flag.

---

## 3. ✅ RESOLVED — The two bundle producers now agree, bit for bit

The system builds edge bundles two different ways, and they are **not equivalent**:

| Producer | Vectors per student | Result on this cohort |
|---|---|---|
| `enroll.py` → `SubCenterEmbeddingAggregator` | **3 sub-centers** | 337 students → 1011 vectors |
| `compile_edge.py` → `edge_compiler` (`session-centroid`) | **1 centroid** | 339 students → 339 vectors |

The P0-2 sub-center design exists specifically so lookup can max-sim across pose clusters (frontal / left-profile / right-profile) — that was the fix for yaw-invariance. **The hub-backed compile path collapses all ~45 variants into a single averaged vector**, which is precisely the "collapsed centroid" weakness sub-centers were introduced to eliminate.

So the workaround for §2 (use `compile_edge`) silently downgrades the index design.

`edge_compiler` does support `aggregation_mode="all"` (~45 vectors/student), but that is a third, different layout — larger and unclustered.

**Decision needed:** which layout is canonical for edge deployment?

| Option | Trade-off |
|---|---|
| **Sub-centers (3/student)** — make `edge_compiler` cluster too | Preserves the P0-2 design end-to-end. Needs k-means in the compiler. **My recommendation.** |
| **Session-centroid (1/student)** — drop sub-centers | Smallest index, fastest search, weakest on profile poses. |
| **All variants (~45/student)** | Best recall, ~45× index size (would be ~15k vectors here — still trivial at this scale). |

**Sub-centers were made canonical, and the two producers were unified.**

- The spherical k-means was extracted into `pipeline/spherical_kmeans.py` as the
  single implementation both producers call.
- `compile_edge_bundle` gained `aggregation_mode="sub-center"` and it is now the
  default. `session-centroid` and `all` remain available.

### The subtle bug this exposed

Unifying the code was not sufficient. A live comparison of the two producers came
back **DIVERGENT**, with per-sub-center cosines of 0.61-0.99.

Cause: `FaceEmbedding.id` is a `uuid4`, so the hub returns rows in an order that is
effectively random relative to the order enrollment generated the variants in. The
old k-means seeded its initial centroids by picking random *indices*
(`rng.choice`), which makes the result depend on row order. Measured directly: a
mere permutation of the same vectors moved sub-centers by cosine 0.79-0.99.

This was worse than a cosmetic mismatch. It meant a database restore that
reassigned ids would silently change the deployed bundle.

**Fix:** initialization is now content-derived — farthest-point (maximin) selection
seeded from the direction least aligned with the cohort mean — and empty-cluster
reseeding picks the least-covered row rather than a random one. The routine is now
a function of the vector *set*, not its order. `random_state` is retained for API
compatibility but no longer influences the outcome.

**Verified against the live hub:**

```
enrollment  : 1011 vectors, 337 students, IndexHNSWFlat
compile_edge: 1011 vectors, 337 students, IndexHNSWFlat
same shape       : 337/337
within 1e-5      : 337/337
max abs elem diff: 7.451e-08        (float32 epsilon)
VERDICT: IDENTICAL
```

**No recognition regression** from the init change — rank-1 re-verified on all 337
enrollment portraits:

| | before | after |
|---|---|---|
| rank-1 accuracy | 100.00% | **100.00%** |
| mean top-1 cosine | 0.9455 | 0.9449 |
| min top-1 cosine | 0.8951 | **0.8995** |

### Also found while verifying

`./edge` was never bind-mounted in `docker-compose.yml`, unlike `pipeline/`,
`utils/` and `hub/`. The container therefore ran the edge compiler baked into the
image at build time, which is what produced a misleading "337 vectors" result from
code that should have produced 1011. The mount has been added.

---

## 4. Lifecycle operations — verified behaviour

All exercised against the live database.

| Mode | Command | Result |
|---|---|---|
| `move_student` | `--mode move_student --student-id X --move-to 3/AIML/B` | ✅ section updated, all 47 embeddings retained |
| `delete_student` (soft) | `--mode delete_student --student-id X` | ✅ student + 47 embeddings deactivated |
| `delete_student --hard-delete` | | ✅ *after L-2 fix* — cascade clean, 0 orphans |
| `reactivate_student` | `--reactivate-embeddings` | ✅ *after L-1 fix* — restores exactly 47 |
| `incremental` | `--mode incremental` | ⚠️ DB correct, **bundle truncated** (§2) |
| `bulk_actions` | `--changes-csv` | Not exercised — supports enroll/update/move/delete/reactivate |

**Edge propagation.** Delete and move only affect the edge index after a recompile — HNSW has no in-place deletion. The code warns about this and `--compile-edge` auto-compiles impacted targets. That design is correct, but it means **a deleted student stays recognisable at the edge until the next compile and push**. For a student who has left the institution, that is a real access-control gap worth an SLA.

---

## 5. Database observations

**Schema is sound** after the fixes: proper FKs with cascade, sensible indexes (`ix_fe_student_active`, `ix_fe_session_lookup`, `ix_fe_pool_slot`), pgvector `vector(512)` column, UUID PKs.

**Hierarchy is flatter than the code implies.** Only 5 nodes exist, all of `node_type = 'section'`:

```
3/AIML/A   3/AIML/B   3/AIML/C   3/AIML/D   3/AIML/E
```

`NodeType.university`, `.year` and `.branch` are declared but **never instantiated** — `_get_or_create_section` creates the leaf with a slash-joined `full_path` and no parent chain, so `parent_id` is always NULL and the self-referencing `children`/`parent` relationships are dead weight. Subtree queries work only because they do a `LIKE 'prefix/%'` string match.

Also note `"3"` is **year of study**, not a calendar year, while every docstring shows `2026/CSE/A`. Harmless today, but a real ambiguity once a second cohort exists — `3/AIML/A` in 2026 and in 2027 are different people with the same path.

**No orphan rows, no NULL-FK rows** after cascade fix.

---

## 6. Variant generation

**Tier-1 (21 variants)**, all verified present:

```
brightness_up, brightness_down, rotate_left, rotate_right, flip_horizontal,
gaussian_blur, jpeg_compress, grayscale, clahe_contrast, iso_noise,
motion_blur, random_erasing, color_jitter, cutout, downscale_upscale,
codec_cascade, histogram_stretch, distance_subpixel, side_window_left,
side_window_right, fluorescent_tint
```

Run in a 4-worker `ThreadPoolExecutor` (safe — OpenCV/NumPy release the GIL), seeded per-variant for reproducibility.

**Tier-2 (pose/geometry)** adds yaw/pitch/roll warps, illumination gradients, occlusion, distance simulation, SQI normalisation and glasses overlay — **now active** after the `libgles2` fix.

**Measured on 360 students:** 44.7 accepted variants/student, **98.6% accept rate**.

**The identity filter is the right design.** Every variant is embedded and compared against the source embedding; only those scoring ≥ `identity_check_threshold` (0.48) are kept. A variant that distorts identity is discarded rather than poisoning the template. The 98.6% accept rate says the augmentations are conservative enough to preserve identity.

---

## 7. Image resolution and filters — the biggest free win

**Every classroom test photo has been through WhatsApp.**

| Property | Measured |
|---|---|
| Resolution | 0.79 – 1.92 MP (max 1600×1200) |
| Compression | **0.87 – 2.04 bits/pixel** |
| EXIF | **fully stripped** on all files |
| Filenames | `WhatsApp Image 2026-04-14 at ...` |

WhatsApp downscales to ~1600 px on the long edge, recompresses, and strips EXIF — all three signatures are present. **The pipeline has never seen the camera's actual output.**

Why this matters: §6 of the production report showed recognition needs ≥60 px faces, and 90% of detected faces are below that. If the originals are 12 MP (4000×3000), WhatsApp cost **6× in pixel count / ~2.5× linear**. A face that is 40 px after WhatsApp was ~100 px in the original — which lands in the band where recognition succeeds 63–100% of the time.

**Getting the original files off the camera or phone — via USB, SD card, or a file transfer that does not recompress — is free and could move recognition more than any model change.** It should be tested before any hardware purchase.

### Detector input size — hypothesis tested and rejected

I suspected `input_size=(640, 640)` was capping small-face detection. **Measured across 6 photos:**

| input_size | faces | ≥60 px | ms/img |
|---|---|---|---|
| 640×640 | 144 | 0 | 253 |
| 1024×1024 | 148 | 0 | 82 |
| 1280×1280 | 146 | 0 | 88 |
| 1600×1600 | 148 | 0 | 118 |

Raising it gains ~3% more detections and **zero** additional ≥60 px faces. The binding constraint is source resolution, not detector configuration. Recognition crops are taken from the full-resolution frame, so detection scale does not limit embedding quality. **Not a bottleneck — hypothesis withdrawn.** (1024 is marginally better and no slower; worth taking, but it is not a fix.)

---

## 8. Bottlenecks

| Stage | % wall-clock | Note |
|---|---|---|
| `gpu_batch_validate` | **87.8%** | Embedding ~45 variants/student through ResNet-50 |
| `preprocess_quality` | 4.4% | |
| `hub_db_write` | 2.5% | |
| everything else | <2% | |

Throughput **0.93 students/sec** → ~3 hours for 10,000 students.

Only one stage is worth optimising. Options, in order of confidence:

1. **Switch variant validation to `w600k_mbf.onnx`** (MobileFaceNet, 13 MB) instead of `w600k_r50.onnx` (ResNet-50, 166 MB) — ~27× less compute. Needs an accuracy check first; enrollment is offline so ResNet-50 is defensible.
2. **`cudnn_conv_algo_search: HEURISTIC`** — the first chunk takes 31 s vs a 3.8 s mean, which is EXHAUSTIVE algorithm search.
3. **Fix the static output shape.** The recognizer graph declares `{1,512}` output while accepting a dynamic batch, producing a warning on every chunk (`does not match actual shape of {182,512}`). Benign but may block optimisations and it floods the logs.

I already **withdrew** an earlier `batch_chunk_size` recommendation — measurement showed it non-monotonic (2→10.6 s, 4→28.4 s, 6→11.2 s, 8→51.7 s), i.e. GPU memory pressure, not a tunable trend.

---

## 9. Problems I do not have a clean solution for — your input wanted

1. ~~**Canonical bundle layout** (§3).~~ **Resolved** — sub-centers are canonical and both producers now emit them identically. Whether `all`-variants (~45/student) would beat 3 sub-centers on FAR/FRR is still an open measurement, but it is now a tuning question rather than an inconsistency.
2. ~~**Incremental bundle semantics** (§2).~~ **Resolved** — option B implemented and enforced.
3. **Deleted-student propagation latency** (§4). How long may a departed student remain recognisable at the edge? That is a policy question that determines whether recompile-and-push must be automatic.
4. **Hierarchy year semantics** (§5). `3/AIML/A` is year-of-study, so paths collide across cohorts. Migrating to `2026/AIML/A` (intake year) is a schema change affecting existing data.
5. **Restoration** — I was building an image adding torch + `codeformer-pip` when you stopped it. It is verified to work (weights load with 0 missing keys, forward pass runs), but it costs ~3 GB and, per §7, cannot recover detail that was never captured. **My advice: do not build it until the WhatsApp/resolution question is settled** — it is unlikely to be the lever that matters.
6. **Whether the 23 rejected enrollment photos can be salvaged.** They failed on `low_detection_confidence` / `extreme_pitch_down`. Re-photographing is reliable; automated recovery is not.

---

## 10. Correction to my earlier report

My production report stated *"No installable CodeFormer arch package exists (§5). Requires vendoring."* **That was too broad and it is wrong.**

Verified in-container: `codeformer-pip` 0.0.4 and `codeformer` 0.0.11 both download from PyPI. Only `codeformer-pytorch` — the name in `requirements.txt` — genuinely does not exist.

Going further than the external review in `report.md`, which speculated the package was "not a validated drop-in", I **tested** it:

```
torch 2.4.1+cpu | torchvision 0.19.1+cpu
ARCH IMPORT: OK
CONSTRUCT:   OK  params=94.1M
WEIGHTS:     loaded  missing=0  unexpected=0
FORWARD:     OK  out (1, 3, 512, 512)
functional_tensor references: (none)
```

So `codeformer-pip` **is** a working drop-in on the current stack: your shipped `codeformer.pth` loads with a perfect state-dict match, and the package vendors its own BasicSR subset with no reference to the removed `torchvision.transforms.functional_tensor`. `pipeline/restoration.py` already probes `codeformer.basicsr.archs.codeformer_arch` **first** — the exact module it provides. Only the documented package name was wrong.

The review's engineering *caution* still stands and I agree with it: restoration optimises perceptual quality, not identity preservation, so it must be validated on Δcosine / FAR before being enabled — not on whether output looks sharper. The pipeline already has the right guardrail (`max_similarity_drop: 0.03` with rollback).

---

## 11. Verification status

| | |
|---|---|
| Tests | **258 passed**, 1 skipped |
| Lint | ruff clean |
| Lifecycle ops | move / soft-delete / hard-delete / reactivate verified on live DB |
| DB integrity | 337 students, **0 orphan embeddings**, 0 NULL FKs |
| Cascade delete | verified — hard delete removes embeddings, no orphans |
| Reactivate scoping | verified — 47 in, 47 out (was 995) |
| Tier-1 variant count | verified — 21 declared, 21 emitted |

**Uncommitted at time of writing:** `Dockerfile.base`, `Dockerfile.enrollment`, `Dockerfile.enrollment.ci`, `hub/database_manager.py`, `hub/models.py`, `pipeline/tier1_classical.py`, `tests/test_tier1.py`, plus new `docker/Dockerfile.restoration`.
