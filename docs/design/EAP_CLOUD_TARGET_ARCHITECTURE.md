# SmartClass EAP — Cloud-Native Target Architecture

**Design premise:** same as the attendance-runtime redesign — cost is off the table. Every choice is made for accuracy, correctness, and long-term maintainability, not for fitting on embedded hardware. Where the original EAP made a compromise for edge constraints (small backbones, file-based Faiss, hand-rolled clustering), this document says so and picks the stronger option. Every concrete bug found in the earlier EAP audit (`00`–`05` review set) is fixed by construction here, not patched after the fact.

This is the enrollment-side counterpart to `SA_05_CLOUD_TARGET_ARCHITECTURE.md` — they're meant to share infrastructure (same Postgres cluster, same KMS, same observability stack), since the EAP's output (identity vectors) is exactly what the attendance runtime's Layer 6 (Identity Vector Search) consumes.

---

## 0. One-paragraph summary

A student's enrollment photo is uploaded once. A cloud GPU pipeline runs real 3D-geometry-aware augmentation (not the flat 2D gradient approximation the original used), generates embeddings across a larger, retrained ensemble (including a MagFace-style quality-aware backbone, which needed a training pipeline the edge-only version never had budget for), verifies identity consensus across multiple independent models, clusters the results with a mathematically correct spherical algorithm, and writes the result to a managed vector database that the attendance runtime reads directly — no more manually-compiled HNSW files copied to edge devices. A drift-healing service runs continuously in the background with a real benchmark harness validating that every change actually improves accuracy, instead of the illustrative-only benchmark tables the original design docs shipped with.

---

## 1. Layer-by-layer architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 1 — ENROLLMENT INTAKE                                              │
│  Admin web app / mobile capture app → upload API (photo + metadata)     │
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
│ LAYER 4 — SYNTHESIS / AUGMENTATION ENGINE (GPU autoscaled pool)         │
│  Tier-1 classical augmentation (gamma, blur, noise) —unchanged, cheap  │
│  Tier-2 REAL 3D-geometry pose warp + Spherical-Harmonics relighting    │
│  using actual per-vertex MediaPipe mesh normals (not the placeholder  │
│  hemispherical grid from the original design) — now affordable        │
│  because GPU budget isn't capped by an edge device                    │
│  Output → topic: augmented_variants (up to 25+ crops/student, or more │
│  now that generation cost doesn't have to be rationed)                │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ LAYER 5 — EMBEDDING GENERATION (GPU batch pool, retrained ensemble)     │
│  AdaFace IR-18 + ArcFace + MobileFaceNet (existing three) PLUS a        │
│  MagFace-quality-aware backbone (needs the training pipeline in        │
│  Layer 12 — infeasible on the edge-only budget, feasible here)         │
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
│  Managed vector DB (same Qdrant/Milvus/pgvector cluster as the         │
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

### Layer 4 — Synthesis / Augmentation Engine
Keep Tier-1 classical augmentation as-is (cheap, no reason to change it). Replace the Tier-2 illumination model with the **real** spherical-harmonics relighting that the original enhancement proposal specified mathematically but implemented with a placeholder hemispherical normal grid instead of actual MediaPipe mesh geometry. With cloud GPU budget, computing real per-vertex normals from the full 478-point face mesh and projecting proper Basri-Jacobs SH lighting is affordable — this was previously deprioritized specifically because of the edge compute budget the original review flagged.

### Layer 5 — Embedding Generation
The three-backbone ensemble (AdaFace, ArcFace, MobileFaceNet) stays — it was a good design. Add a fourth backbone trained with a MagFace-style magnitude-aware adaptive margin, which requires retraining (or fine-tuning with a MagFace head) — something the earlier review correctly flagged as "the most expensive item in either report" and out of scope for an edge-constrained budget. It's in scope now. This directly addresses the original system's core weakness: a fixed angular margin that doesn't distinguish high-quality frontal shots from borderline blurry ones, which is exactly the mechanism behind false rejections as students' faces naturally change.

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
This directly addresses a gap found in the earlier review: the original design documents' TAR/FAR benchmark tables (99.4% here, 98.1% there) had no actual benchmark harness behind them anywhere in the codebase — they were illustrative, not measured. The cloud design includes a **real evaluation pipeline**: a held-out validation set of enrolled students with known ground truth, run automatically on every model or clustering-algorithm change, producing actual TAR@FAR curves before anything is promoted to production. No architectural change (spherical K-Means, MagFace backbone, SH relighting) ships without a before/after number from this harness — which is the only way to know if any of these fixes actually help, rather than trusting the math being individually correct to mean the end-to-end system improved.

### MLOps
A proper training pipeline (needed for the MagFace backbone in Layer 5, and useful for PLDA identity/age disentanglement if enough longitudinal multi-session data accumulates over a few years) with model versioning and canary rollout — same model-registry approach as `SA_05`'s Layer 14, shared infrastructure.

---

## 4. What stays exactly the same (already correct)

- SCRFD → landmark-guardrail → MiniFASNet preprocessing order and logic.
- Tier-1 classical augmentation.
- The three-backbone ensemble concept (AdaFace/ArcFace/MobileFaceNet) — extended, not replaced.
- DBSCAN-based drift detection math and thresholds.
- The `hub/models.py` schema design (`OrganizationNode`, `FaceEmbedding` with `session_version`).
- K=3 pose sub-centering as a concept (frontal/left/right) — only the clustering *algorithm* changes, not the idea.
- Dual-model consensus verification as a concept — only how "required" is enforced changes.

## 5. What this buys you that the edge-only design structurally couldn't

- A MagFace-quality-aware backbone (needed retraining compute the edge budget never had).
- Real per-vertex SH relighting instead of a placeholder normal grid (needed GPU budget for full mesh geometry processing).
- Zero sync lag between enrollment and searchability (needed a managed database instead of a file-copy step to edge devices).
- An actual benchmark harness validating every change (always possible in principle, but consistently deprioritized under edge/cost constraints in the original design).

## 6. Honest trade-off, even without a cost ceiling

Enrollment now depends on network connectivity to the cloud pipeline — the original edge-autonomous design could enroll a student with zero internet connection, which this design cannot. If a site needs to enroll students during a genuine multi-hour outage, keep a minimal local fallback path (basic SCRFD + single-backbone embedding, queued for full cloud reprocessing once connectivity returns) rather than assuming cloud connectivity is always available. This is the one place "no cost constraint" doesn't mean "no constraint at all."
