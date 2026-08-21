# SmartClass EAP — Cloud-Native Target Architecture

**Design premise:** same as the attendance-runtime redesign — cost is off the table. Every choice is made for accuracy, correctness, and long-term maintainability, not for fitting on embedded hardware. Where the original EAP made a compromise for edge constraints (small backbones, file-based Faiss, hand-rolled clustering), this document says so and picks the stronger option. Every concrete bug found in the earlier EAP audit (`00`–`05` review set) is fixed by construction here, not patched after the fact.

This is the enrollment-side counterpart to `SA_05_CLOUD_TARGET_ARCHITECTURE.md` — they're meant to share infrastructure (same Postgres cluster, same KMS, same observability stack), since the EAP's output (identity vectors) is exactly what the attendance runtime's Layer 6 (Identity Vector Search) consumes.

---

## 0. One-paragraph summary

A student enrolls once with a short **guided video** (a few seconds of natural head turn), not a single static photo. Real frames covering real pose and lighting variation replace synthetic augmentation as the primary data-scarcity fix — cheaper to build, more accurate, and it removes an entire class of bugs (homography math, placeholder-normal relighting) by not needing them. A cloud GPU pipeline scores and selects the best real frames, generates embeddings across a larger ensemble (adding a ViT-based backbone like LVFace, which needed a training/fine-tuning budget the edge-only version never had), verifies identity consensus across multiple independent models, clusters the results with a mathematically correct spherical algorithm, and writes the result to a pgvector-backed Postgres table that the attendance runtime reads directly — no more manually-compiled HNSW files copied to edge devices. A drift-healing service runs continuously in the background with a real benchmark harness validating that every change actually improves accuracy, instead of the illustrative-only benchmark tables the original design docs shipped with.

---

## 1. Layer-by-layer architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 1 — ENROLLMENT INTAKE (GUIDED VIDEO CAPTURE)                       │
│  Admin web app / mobile capture app → guided 3-5s head-turn video      │
│  capture (replaces single-photo intake) → upload API                   │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 2 — INGESTION QUEUE                                                │
│  Kafka topic: enrollment_intake, keyed by student_id                    │
│  (replaces the CLI-driven enroll.py batch runner — enrollment becomes   │
│  an event, not a script invocation)                                     │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 3 — PREPROCESSING & SECURITY GATE (GPU autoscaled pool)           │
│  SCRFD detection → CLAHE fallback → 3D MediaPipe landmark guardrail    │
│  (blink/yaw/occlusion) → MiniFASNet PAD (hard reject / flag-for-review)│
│  Output → topic: verified_intake                                        │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 4 — REAL-FRAME SELECTION & FUSION (GPU autoscaled pool)          │
│  Replaces the original synthetic Tier-1/Tier-2 augmentation engine    │
│  entirely. Extracts candidate frames from the guided enrollment       │
│  video, scores each for quality (blur, pose angle, illumination),     │
│  keeps a diverse real-pose subset (frontal + natural left/right turn  │
│  + natural lighting change) — no synthetic warps, no relighting math  │
│  Output → topic: selected_frames (typically 8-15 REAL frames/student, │
│  covering genuine pose/lighting variation instead of approximated it) │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 5 — EMBEDDING GENERATION (GPU batch pool, retrained ensemble)     │
│  AdaFace IR-18 + ArcFace + MobileFaceNet (existing three) PLUS a        │
│  ViT-based LVFace-class backbone (needs the training/fine-tuning       │
│  pipeline in Layer 12 — infeasible on the edge-only budget, here now)  │
│  Batched across ALL students in the intake queue, not per-student      │
│  chunking — this was already the right idea in the original design,    │
│  just scaled up                                                        │
│  Output → topic: candidate_embeddings                                   │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 6 — DUAL/MULTI-MODEL IDENTITY VERIFICATION GATE                   │
│  Primary (ArcFace family) + Secondary (CVLFace ViT-B KP-RPE) consensus │
│  check — SAME logic as original, but the gate is now MANDATORY BY      │
│  CONSTRUCTION: there is no config flag that can silently disable the   │
│  secondary model, because the verification service is a separate      │
│  microservice the embedding service calls synchronously and blocks    │
│  on — you cannot "forget to require" a network call the way you can    │
│  forget a boolean in a YAML file                                       │
│  Output → topic: verified_embeddings                                    │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 7 — CLUSTERING & SUB-CENTER AGGREGATION                            │
│  TRUE spherical K-Means (cosine-based iterative assignment, not        │
│  Euclidean K-Means + post-hoc renormalization) — K=3 pose sub-centers  │
│  Session aggregation via SVD-based geodesic centroid (not arithmetic   │
│  mean) — fixes the vector-shrinkage/angular-distortion bug from the    │
│  original edge_compiler.py                                             │
│  DPP-based diversity check for any dynamic append-only slots (fixes    │
│  the inverted K-Means-inertia accept/reject bug from the original      │
│  lru_subcenter_pool.py, and this time it's actually wired into the     │
│  pipeline instead of being orphaned dead code)                         │
│  Output → topic: identity_vectors                                       │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 8 — VECTOR INDEXING & SYNC                                         │
│  PostgreSQL + pgvector (same cluster/partitioning scheme as the       │
│  attendance runtime's Layer 6) — one collection per section, written   │
│  directly here. NO MORE manual HNSW-file compilation + copy-to-edge    │
│  step — the attendance runtime queries the same live database the     │
│  enrollment pipeline just wrote to, so there's no sync lag and no      │
│  "edge index is stale" class of bug at all                             │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 9 — DRIFT HEALING & CONTINUOUS ADAPTATION (scheduled service)     │
│  DBSCAN cosine-density outlier detection — SAME logic as original,     │
│  already correct, now runs against live vector-DB data continuously   │
│  instead of as an offline nightly job                                  │
│  Online hyperspherical EMA adaptation on high-confidence verification  │
│  hits — implemented as a BATCHED RECOMPILE, not a live in-place index  │
│  mutation (the original proposal admitted IndexHNSWFlat can't support  │
│  point updates; a managed vector DB with proper upsert semantics       │
│  removes that constraint entirely)                                     │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 10 — PERSISTENCE                                                   │
│  PostgreSQL + pgvector (hub database — OrganizationNode / FaceEmbedding│
│  models port over unchanged, they were already well-designed)          │
│  Object storage for enrollment photos and augmented crops, versioned   │
│  KMS-managed encryption for everything at rest — no plaintext copies   │
│  can exist because the storage layer encrypts by default (fixes the   │
│  "plaintext FAISS artifacts kept for backward compatibility" issue     │
│  found in the related Smart_attendance backend's enrollment.py)        │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 11 — REVIEW & COMPLIANCE                                          │
│  Manual review queue for MiniFASNet "flag" cases (screen glare, etc.)  │
│  — same concept as original, now a proper reviewer web UI backed by    │
│  the same Postgres cluster, not a CSV file on a single edge device     │
└─────────────────────────────────────────────────────────────────────────┘

  Cross-cutting: SECURITY, OBSERVABILITY & BENCHMARKING, MLOPS — below.
```

---

## 2. Layer details

### Layer 1–2 — Intake & Queueing
Enrollment stops being a CLI script (`enroll.py`) run by an administrator against a local file directory, and becomes a normal event-driven upload: a photo comes in through a web/mobile client, lands in an object-storage bucket, and an event is published to Kafka. This gets you retry semantics, horizontal scaling for enrollment bursts (e.g., start-of-year mass enrollment of an entire incoming class), and an audit trail for free, none of which a batch CLI script gives you.

### Layer 3 — Preprocessing & Security Gate
Unchanged logic from the original — SCRFD → CLAHE fallback → MediaPipe landmark guardrail → MiniFASNet PAD — because this part of the design was already sound. It moves to a GPU-backed autoscaled pool instead of running on the enrollment operator's local machine, so a batch of 500 new-semester enrollments doesn't take hours serially.

### Layer 4 — Real-Frame Selection & Fusion (replaces the Synthesis/Augmentation Engine entirely)
**This is the biggest change from the original design, and it's worth stating plainly: the synthetic augmentation pipeline (Tier-1 classical + Tier-2 homography pose-warp + spherical-harmonics relighting) should be replaced, not upgraded.**

The original design's premise — a single enrollment photo isn't enough real information to build a robust identity template — is a genuine, well-studied problem in face-recognition research (it's formally called the "Single Sample Per Person," or SSPP, problem). But synthetic augmentation is one of several answers to that problem, not the only one, and it's not the strongest one when you can simply capture more real information instead. The literature on this is direct: video-based face recognition can exploit much more information than still-to-still matching, because it captures genuine temporal and appearance variation instead of an approximation of it, and template-based recognition already assumes you're fusing multiple real images or video frames of the same identity captured under varying pose and illumination into one representation — this is the normal way production template-based systems work, not an exotic alternative.

**What replaces the augmentation engine:** enrollment captures a short guided video (3-5 seconds — ask the student to slowly turn their head left, then right, while the frame stays centered) instead of one photograph. This is not a new UX burden — it's roughly what commercial liveness-check systems already ask users to do, so it doubles as your liveness proof instead of needing MiniFASNet PAD to be run against a static image. From the video, the pipeline:
1. Extracts candidate frames and runs the same quality/landmark checks the original preprocessing already had (SCRFD, blink/yaw guardrails, MiniFASNet).
2. Scores frames for quality and pose diversity — a well-established technique in video-based face recognition literature, since using every frame including poor-quality ones actually degrades accuracy compared to a curated best subset.
3. Keeps a diverse, *real* subset (typically 8-15 frames) spanning frontal, natural left-turn, and natural right-turn poses, plus whatever natural lighting variation occurred during the few seconds of capture.

**Why this is better than upgrading the synthetic pipeline, not just cheaper to build:**
- It removes the two most bug-prone parts of the original design outright (homography-based pose warping and SH relighting) instead of fixing their placeholder-math implementations — real pose and lighting variation don't need to be mathematically approximated at all if you just capture more of it.
- Real frames don't have an "is this synthetic artifact actually representative of a real face at that angle" question hanging over them the way a homography-warped or SH-relit synthetic crop does — every frame fed into embedding generation is something a camera actually saw.
- It naturally increases the number of *real* liveness signals (natural micro-motion across the video) rather than relying solely on a single-frame PAD classifier.

**When synthetic augmentation still earns a place:** keep a lightweight synthetic-augmentation fallback path for degraded cases only — e.g., a legacy single-photo enrollment record from before this redesign, or an enrollment where guided video capture genuinely isn't possible (a photo submitted by a records office, not the student in person). For that fallback path, the original Tier-1 classical augmentation (gamma/blur/noise) is still fine as a cheap way to add minor tolerance, but don't invest further in the Tier-2 pose/relighting synthesis — it isn't worth building correctly when the guided-video path is available for the overwhelming majority of enrollments.

### Layer 5 — Embedding Generation
The three-backbone ensemble (AdaFace, ArcFace, MobileFaceNet) stays — it was a good design. Add a fourth, ViT-based backbone in the LVFace/TopoFR family, which requires retraining or fine-tuning — something the earlier review correctly flagged as "the most expensive item in either report" and out of scope for an edge-constrained budget. It's in scope now, and it's a stronger pick than the MagFace-only upgrade originally proposed: current published benchmarks show newer ViT-based models like LVFace surpassing both TopoFR and MagFace-era approaches on IJB-C verification accuracy. Whichever you add, its value is now compounded by Layer 4 — a better backbone plus real multi-pose frames should outperform a better backbone plus synthetic ones.

### Layer 6 — Dual/Multi-Model Identity Verification Gate
This is the fix for the single most damaging live bug found in the earlier audit: the original system's secondary-model requirement was a boolean in a YAML file (`cvlface.required: true/false`) that could be — and was — silently flipped to `false`, disabling the entire cross-verification safety net with no runtime error. In this design, the secondary model isn't a config-gated in-process call; it's a **separate microservice** that the primary embedding service calls synchronously as a required step in the pipeline graph. There's no boolean to flip — removing the check means removing a pipeline stage entirely, which shows up immediately in the pipeline's DAG visualization and in monitoring as a missing stage, not as a quietly-changed config value.

### Layer 7 — Clustering & Sub-Center Aggregation
Three fixes to real bugs, all previously scoped as "worth doing, low urgency" precisely because they were contained, well-understood fixes independent of infrastructure — cloud migration doesn't change the fix, but it's a natural point to apply them:
1. **True spherical K-Means** (cosine-based iterative assignment) instead of Euclidean K-Means + post-hoc L2 renormalization.
2. **SVD-based geodesic session centroid** instead of a plain arithmetic mean, which was shown to shrink and distort the centroid's angular position whenever a session had high pose variance.
3. **DPP-based diversity check** for any dynamic append-only pool (replacing the K-Means-inertia check that was proven to have inverted accept/reject logic — it rejected exactly the new-appearance vectors it should have accepted). Unlike the original codebase, where this logic lived in a module (`lru_subcenter_pool.py`) that was never actually wired into the running pipeline, this design wires it in from day one as part of Layer 7 — no orphaned modules.

### Layer 8 — Vector Indexing & Sync
This eliminates an entire category of bug by removing the mechanism that caused it. The original design compiled a Faiss HNSW index file on the hub, then had to sync that file out to edge devices — any lag, partial write, or version mismatch in that sync step is a stale-index bug waiting to happen. In the cloud design, enrollment writes directly to the same managed vector database the attendance runtime reads from (Layer 6 of `SA_05`). There is no file to compile, copy, or go stale — a newly enrolled student is searchable the moment the write transaction commits.

### Layer 9 — Drift Healing & Continuous Adaptation
The DBSCAN-based drift detection was already mathematically sound in the original design and is unchanged here. What changes is the EMA-based online template adaptation: the original proposal's own sample code admitted that `IndexHNSWFlat` doesn't support in-place vector mutation, so a live "reconstruct-and-overwrite" approach was never actually implementable as specified. A managed vector database with real upsert support removes that limitation — a high-confidence verification hit can update a student's sub-center vector as a normal database write, batched on a short interval (e.g., every few minutes) rather than attempted as an unsafe per-event live index mutation.

### Layer 10 — Persistence
The existing `hub/models.py` design (`OrganizationNode` with slash-joined `full_path`, `FaceEmbedding` with incrementing `session_version`) was already well-designed and ports over unchanged — no reason to redesign a schema that wasn't broken. What changes is everything around it: KMS-managed encryption at rest by default closes the "plaintext copies kept for backward compatibility" gap found in the related attendance-backend audit, and this applies to both systems since they should share the same storage/KMS infrastructure.

### Layer 11 — Review & Compliance
The manual review queue for `SpoofReviewRequired` cases (screen glare, uncertain liveness) keeps its original purpose but moves from a CSV file sitting on one edge device to a proper reviewer queue backed by the shared Postgres cluster — reviewable from anywhere, with an audit trail of who approved what.

---

## 3. Cross-cutting layers

### Security
Same posture as `SA_05`'s Layer 12 — KMS-managed keys, secrets manager, mTLS between services, audit logging separate from operational data. Enrollment-specific addition: every enrollment write is attributed to the authenticated staff account that performed it (already true in the original `require_role("superadmin", "admin")` gating on enrollment routes — that part was correct and carries forward unchanged).

### Observability & Benchmarking
This directly addresses a gap found in the earlier review: the original design documents' TAR/FAR benchmark tables (99.4% here, 98.1% there) had no actual benchmark harness behind them anywhere in the codebase — they were illustrative, not measured. The cloud design includes a **real evaluation pipeline**: a held-out validation set of enrolled students with known ground truth, run automatically on every model or clustering-algorithm change, producing actual TAR@FAR curves before anything is promoted to production. No architectural change (spherical K-Means, the LVFace-class backbone, or the switch from synthetic augmentation to real-frame selection) ships without a before/after number from this harness — which is the only way to know if any of these fixes actually help, rather than trusting the math or the intuition being individually sound to mean the end-to-end system improved. This matters especially for the Layer 4 change: "real frames should beat synthetic ones" is well-supported by the literature in general, but confirming it on *your* students, *your* cameras, and *your* enrollment conditions is exactly what this harness is for.

### MLOps
A proper training pipeline (needed for the LVFace-class backbone in Layer 5, and useful for PLDA identity/age disentanglement if enough longitudinal multi-session data accumulates over a few years) with model versioning and canary rollout — same model-registry approach as `SA_05`'s Layer 14, shared infrastructure.

---

## 4. What stays exactly the same (already correct)

- SCRFD → landmark-guardrail → MiniFASNet preprocessing order and logic.
- Tier-1 classical augmentation — but now scoped only to the legacy/fallback single-photo enrollment path, not the primary flow (see Layer 4).
- The three-backbone ensemble concept (AdaFace/ArcFace/MobileFaceNet) — extended, not replaced.
- DBSCAN-based drift detection math and thresholds.
- The `hub/models.py` schema design (`OrganizationNode`, `FaceEmbedding` with `session_version`).
- K=3 pose sub-centering as a concept (frontal/left/right) — only the clustering *algorithm* changes, not the idea.
- Dual-model consensus verification as a concept — only how "required" is enforced changes.

## 5. What this buys you that the edge-only design structurally couldn't

- A ViT-based LVFace-class backbone (needed retraining/fine-tuning compute the edge budget never had).
- Real multi-pose, multi-lighting frames from guided video capture, replacing an entire synthetic-augmentation engine (needed a few extra seconds of enrollment UX and cloud-side frame scoring, not something an edge device enrollment kiosk was built around).
- Zero sync lag between enrollment and searchability (needed pgvector inside the same Postgres cluster instead of a file-copy step to edge devices).
- An actual benchmark harness validating every change (always possible in principle, but consistently deprioritized under edge/cost constraints in the original design).

## 6. Honest trade-off, even without a cost ceiling

Enrollment now depends on network connectivity to the cloud pipeline — the original edge-autonomous design could enroll a student with zero internet connection, which this design cannot. If a site needs to enroll students during a genuine multi-hour outage, keep a minimal local fallback path (basic SCRFD + single-backbone embedding, queued for full cloud reprocessing once connectivity returns) rather than assuming cloud connectivity is always available. This is the one place "no cost constraint" doesn't mean "no constraint at all."
