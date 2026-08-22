

The core finding
The pipeline works, and it cannot tell you when it isn't doing its job.

In the environment I audited, only 1 of 4 augmentation stages and 1 of 2 identity gates were active — every failure logged one startup warning and proceeded:

MediaPipe fails to construct (protobuf 7.35.1 vs mediapipe 0.10.14 — requirements.txt pins >=0.10.18, installed is 0.10.14). This kills Tier-2 pose synthesis (15 variants: yaw/pitch/roll/shadow/glasses/occlusion) and the quality guardrail.
The guardrail degrades to a no-op — preprocessor.py:373 is literally if not self._mp_detector: return. Closed-eye, yawn, mask and occlusion checks are all skipped. The import guard only catches ImportError, but the real failure is an AttributeError at construction, so _MEDIAPIPE_AVAILABLE stays True.
CVLFace secondary gate fails to load (pip install models), and config sets required: false despite being documented as "P1-1: promoted to required".
Background compositor produces nothing — assets/classroom_refs/ doesn't exist.
The consequence: students enrol from Tier-1 alone — photometric noise and ±15° in-plane rotation, with no out-of-plane pose at all. For a pipeline built to tolerate "head rotations up to 60 degrees", the gallery doesn't support its own recognition task. The run reports success.

One precisely-located bug worth the 30 seconds: save_bundle() writes a hardcoded "index_type": "IndexFlatIP" while the real index is IndexHNSWFlat — confirmed by faiss.read_index() on the production bundle. Both aggregators track the correct value in self._index_type and then ignore it. embedding_aggregator.py:373 and embedding_aggregator_v2_subcenter.py:448.

What's genuinely good
I want to be clear this module is the strongest part of the system: 178 passing tests (vs zero in the frontend), a properly typed SQLAlchemy 2.0 ORM with real constraints (vs 313 raw text() calls in the main backend), correct RNG seeding, SHA-256 bundle checksums with schema versioning, a DPDP-conscious audit logger, and config annotated with the specific defect each value fixes. Sub-center K-Means and source-anchored weighting are the right design choices. Real measured throughput: 337/360 students in 105s.

Improvements
27 recommendations in §6, grouped by correctness / gallery quality / performance / architecture / operations. The highest-value ones:

I-3: make a disabled stage an error, not a warning, unless --allow-degraded is passed. Every finding above was detectable at startup.
I-12: gpu_batch_validate is 29% of runtime at 339 ms per 4-student batch — raising batch_chunk_size is the single biggest perf win.
I-5: the audit log hashes student IDs with unsalted SHA-256; roll numbers like 221FA18101 are a tiny structured space, so it's brute-forceable. Use HMAC.
I-18: inswapper_128.onnx (554 MB) is a face-swap model in a biometric enrollment pipeline, referenced only by the downloader — it needs justification or removal. glintr100.onnx (260 MB) is entirely unreferenced.
Two notes: models/ isn't gitignored, so a git add -A would commit 1.6 GB. And I removed the temporary mini_audit.csv I created for the test run — nothing else in the module was modified.



1. Is CVLFace that important?
Moderately — but I was wrong about why it's failing, and that changes the fix.

I earlier called it "an upstream packaging problem." That was incorrect. The real cause is an incomplete download: the HF repo has 29 files including model.safetensors and the whole models/ package, but your local cache had only 2 (config.json, wrapper.py). wrapper.py does from models import get_model — hence the misleading pip install models error. Nothing upstream is broken.

How important, on evidence: it is genuinely wired in (orchestrator.py:910-979) as a second gate on variant acceptance — each variant must clear both ArcFace and CVLFace cosine thresholds. So it's a gallery-quality filter, not a security control. It doesn't decide who gets enrolled, only which augmented variants of an already-verified face survive. Without it, some variants that drift in ViT space but score fine in ArcFace space enter the gallery — marginally noisier sub-centers.

Verdict: worth fixing, not urgent. It ranks below the classroom-refs gap (I-7), which contributes zero variants today.

Why I couldn't finish it: the small models/*.py files downloaded fine, but the ~350 MB weight blobs stall at 0 bytes in this environment. Not a code problem — the load path is correct and will work once the weights are present. I cleaned up the stalled partials.

2. New findings from this re-check
N-1 — utils/quality_checks.py (582 lines) is completely orphaned. This is a genuine miss: my report marked it ✅ Working, but it has no importer anywhere. Its only reference is backup/scratch_fix.py, whose call signature (strict=True) doesn't even match the current function. It implements resolution, lighting, occlusion (MediaPipe + Haar fallback), and pose checks with eye-aspect-ratio — none of which run. Quality gating isn't absent (the preprocessor does confidence/face-ratio/blur/yaw), but explicit resolution and lighting checks exist and are unused, and validate_photos.py — the tool literally built for photo QA — doesn't use them either.

N-2 — min_valid_variants is alert-only. A student with 1 accepted variant still enrols; only zero blocks it. That variant then gets padded into 3 identical sub-centers. It's documented intent, but nothing marks such an enrolment as thin.

N-3 — precise dead-code figure. A reachability analysis gives ~2,208 lines genuinely dead (quality_checks 582, neural_adapter 582, lru_subcenter_pool 542, ghostfacenet_backbone 502) plus monitoring/ (2,306) which is self-contained but never wired in.

Two corrections to my own report while re-checking: hub/models.py is not orphaned — it's imported relatively by 3 modules and used properly, so my ORM praise stands. And I suspected edge_compiler never set efSearch; it does (lines 128, 133) — no bug.

What I'd do next, ranked
Priority	Item	Why
1	Populate assets/classroom_refs/	Only stage contributing zero variants; it's the real domain gap
2	Wire quality_checks.py into validate_photos.py	582 lines of built QA, unused; adds resolution+lighting gates
3	Complete CVLFace weights	Just needs the download to succeed
4	Make thin enrolments visible	Flag variant_count < min_valid_variants in student_map
5	batch_chunk_size > 4	GPU validate is 29% of runtime
I've only investigated here — no code changed beyond cleaning the stalled download partials. Say the word and I'll implement any of these


Implemented
N-1 — wired the orphaned quality gates in. utils/quality_checks.py (582 lines) now feeds validate_photos.py. I added only the gates the preprocessor genuinely lacks (resolution, lighting), not the ones that would duplicate it (blur, pose, occlusion). New CSV columns: resolution_status, lighting_status, source_issues.

This needed real work, not just wiring. My first attempt rejected 100% of your photos. The cause: check_resolution assumed the face fills 15% of the frame and applied a 300k-pixel whole-frame floor — but your photos are 476×476 cropped ID portraits (0.227 MP), uniformly just under it. I made the gate face-aware: it now takes the measured face_ratio from the detector and tests what actually matters — whether the face region meets the 112×112 recognizer input.

Verified it discriminates:

Input	Verdict
Real 476×476 photo	PASS
300×300 (face ~140px)	FLAG — thin margin
200×200 (face ~93px)	REJECT — below 112px
4000×3000, tiny face	REJECT — the case the old whole-frame rule missed
Darkened / blown out	REJECT
On your real cohort: resolution all PASS, lighting flags genuine overexposure (HIGHLIGHTS: Large overexposed areas) — an actionable signal the pipeline never surfaced.

N-2 — thin enrolments now visible. min_valid_variants is alert-only, so a student with 1 accepted variant still enrols. The bundle provenance now records low_variant_count and per-student low_variant_enrollments.

A design fix I made along the way. My change initially broke 2 existing tests, and the reason mattered: a gate that itself fails was turning a valid photo into REJECT. That's the same silent-degradation pattern I've been criticising. Gates now fail safe and visibly — they record SKIPPED and let the preprocessor's verdict stand. That fixed the tests legitimately rather than by weakening them.

Where measurement overruled my own recommendation
I benchmarked I-12 (raise batch_chunk_size, which I'd called "likely the single biggest win"). The data doesn't support it:

chunk	duration
2	10.6s
4	28.4s
6	11.2s
8	51.7s
Non-monotonic and noisy — GPU memory pressure, not a batch-size trend. I reverted batch_chunk_size to its original 4 and am withdrawing that recommendation until it can be benchmarked on quiet target hardware.

Corrections to my own audit
E-12 was overstated. I reviewed all 13 except: pass sites — nearly all are legitimate optional-import guards or best-effort cleanup. checkpoint_manager doesn't swallow exceptions; it does atomic tmp-file writes and re-raises. The concentration is run_vv_campaign.py alone.
hub/models.py is not orphaned (relative imports fooled my first scan) — the ORM praise stands. edge_compiler does set efSearch.
CVLFace still unfinished. Diagnosis corrected — it's an incomplete download, not upstream packaging. But the ~350 MB weights stall at 0 bytes in this environment; the small .py files come through. Code path is correct and will work once weights land.
Verification
220 EAP tests pass (178 baseline + 42 new), lint clean, end-to-end run on 24 students: 72 vectors, manifest matches actual index, provenance complete, exit 0.

One thing you should know: the main SmartClass stack is down — sc_api/sc_postgres have been replaced by EAP containers (eap-edge-api, eap-hub-db). That's why 5 main-system agent tests now fail: the route navigator hit the EAP stub API (2 routes) instead of the real one (165). Not caused by my changes — git status confirms they're EAP-only. Bring the main stack back up and those should pass agai


Progress so far while the enrollment finishes:

Agent 1 (bundle unification) — completed, but its equivalence claim was false. It extracted spherical_kmeans into a shared module and added aggregation_mode="sub-center" as the default. Its test passed, but when I ran both producers against the live DB the bundles were DIVERGENT — per-sub-center cosines 0.61–0.99.

Root cause I traced: FaceEmbedding.id is a uuid4, so the Hub returns rows in effectively random order relative to enrollment's generation order — and the seeded k-means init picks indices, making the result order-dependent. Its test fed both paths the same rows in the same order, so it only proved "both call the same function."

Fix: replaced random-index init with content-derived farthest-point init (plus order-invariant empty-cluster reseeding). Verified order-invariant across 20 permutations (min cosine 0.99999994). This is also a real robustness win — a DB restore reassigning UUIDs would previously have silently changed the deployed bundle.

Agent 2 (incremental safety) — died mid-task, before writing tests. Its code was sound: quarantines output into partial_bundle/, stamps INCOMPLETE_DO_NOT_DEPLOY.txt plus top-level partial/deployable:false manifest flags, and hard-parser.errors on incremental unless you explicitly choose --compile-edge or --no-compile-edge. I wrote the 10 missing tests.

One of my tests was wrong, not its code — it put the flags at the manifest top level deliberately so consumers trip over them without knowing the provenance schema. I corrected my test to match.

Also found: ./edge was never bind-mounted in compose, so the container silently ran the edge compiler baked in at image build time — that's what produced the misleading "337 vectors" first result. Added the mount.

277 tests passing (up from 258), lint clean.

Still pending: the enrollment re-run (~2 min out), then the live enrollment-vs-compile_edge bundle comparison that has to come back IDENTICAL before I'd call this done

Delivered
12 documents, ~7,850 lines, 66 Mermaid diagrams, all internal links resolving, tests still 277 passing and ruff clean.

Doc	Lines	Diagrams
README (rewritten as entry point)	206	1
01 Architecture	551	8
02 Enrollment pipeline	755	7
03 Augmentation	900	6
04 Embeddings & indexing	940	6
05 Data model	486	6
06 Quality & validation	696	6
07 Edge deployment	1111	6
08 Operations	992	5
09 Performance	488	5
10 Security & compliance	309	5
11 Testing & verification	422	5
Four agents hit the session limit, but three had already written their files (07, 08, 11) — I verified none were truncated. I wrote 10-security-and-compliance.md myself, plus the README, and added 19 more diagrams across the thin docs.

On the diagrams
I dropped the validation script as you said and read the blocks directly. My earlier checker was throwing false positives — ||--o{ in erDiagram and [(...)] cylinders are both valid. The one genuine fix was quoting six cylinder labels ([(text)] → [("text")], strictly safer) and replacing an em dash in a pie-chart title, which is renderer-dependent.

Three real code bugs the agents found while reading
They weren't asked to review, but reading the source carefully surfaced these:

QualityRejectionError was dead code. Defined in orchestrator.py and caught there, but nothing raised it — the preprocessor couldn't import it without a circular import. So every quality rejection bucketed as detection_failed and source_quality_reject never left zero. Moved it beside SpoofReviewRequiredError and raised it properly.
A stale comment I left in edge_compiler.py still claimed the k-means init was order-dependent — false since the farthest-point fix.
deactivate_old_session() doesn't stamp deactivation_reason — the one retirement path leaving NULL. Behaviourally safe (reactivate filters on student_deactivated), documented as a gap rather than silently changed.
Two things worth your attention
EAP_PROJECT_ROOT is never set by enroll.py, despite a comment in io_helpers.py saying it is — only run_vv_campaign.py sets it. The path-traversal guard falls back to CWD, which happens to be /app in the container, so it holds — but by accident rather than by configuration. Listed as a priority action in doc 10.

Several config keys are dead — gaussian_noise_sigma, random_erase_fraction, cutout_fraction, occlusion_top_ratio and others are declared but never read; only 10 of 21 Tier-1 variants are actually YAML-tunable. Documented honestly rather than papered over, but you may want them either wired up or removed