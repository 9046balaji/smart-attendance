# Section-Scoped Multi-Photo Face Recognition — Audit, Fixes & Architecture

> **Status:** Implemented and verified against a live stack.
> **Scope:** `frontend/src/components/camera/` · `services/app/api/routers/attendance/` · `services/app/services/faiss/` · `tests/`
> **Verification:** backend 496 passed · new E2E suite 10/10 · frontend E2E 28/28 · 7/7 containers healthy

---

## 1. Executive summary

The end-to-end flow — React scanner → FastAPI → SCRFD/ArcFace → FAISS → PostgreSQL — was audited line by line against the two planning documents (`implementation_plan.md`, `engineering_report_section_recognition.md`). Every claim in those documents was checked against running code and measured rather than accepted.

**Two defects were found that made the feature non-functional or actively wrong.** Both were invisible to the existing test suite, and one of them would have been made *worse* by following the plan as written.

| # | Defect | Severity | Status |
|---|---|---|---|
| 1 | Recognition endpoint bound to the wrong function — route existed, returned 200, marked nobody | **Critical** | Fixed + regression test |
| 2 | Master FAISS lookup returned the wrong student for 93% of queries | **Critical** | Fixed + measured |
| 3 | Section membership check was tautological — could never fail | High | Architecturally removed |
| 4 | Single-photo only; no cross-photo aggregation | Feature gap | Implemented |

Net change: **1,020 insertions, 372 deletions** across 4 files, plus a 554-line E2E suite.

---

## 2. Defect 1 — the endpoint was dead

### What was wrong

`section_attendance_routes.py` had this shape:

```python
@router.post("/api/v1/sections/{section_id}/attendance/recognize")   # line 432

def _face_bbox_xywh(face) -> list[int] | None:                        # line 434  ← decorator bound HERE
    ...

async def recognize_section_attendance(...):                          # line 452  ← never registered
```

A bounding-box helper had been inserted between the decorator and its handler. Python applied the decorator to the helper. The route registered fine, returned HTTP 200, and `recognize_section_attendance` became unreachable dead code.

**This was introduced by me in an earlier session** when adding the bbox helper. Recording it plainly because the failure mode is worth knowing: nothing errored, nothing logged, and the endpoint kept answering requests.

### Proof, from the live API

```
operationId: _face_bbox_xywh_api_v1_sections__section_id__attendance_recognize_post
parameters : [('face', 'query', True)]
requestBody: NONE
```

The attendance endpoint advertised a `face` **query parameter**, accepted **no request body**, and returned a bounding box.

### Fix

Helper moved above the decorator, with a comment stating why it must stay there. Locked in by `test_recognize_route_is_bound_to_the_handler`, which asserts the `operationId`, the presence of a request body, and that `section_id` is the only parameter — a contract assertion that costs milliseconds and catches the entire class of break.

---

## 3. Defect 2 — the master index named the wrong person

### What was wrong

Enrolment writes **one vector per sub-centre**, three per student:

```
master FAISS index : 1011 vectors
student_map.json   :  337 students
```

`_search_master_with_section_filter` did `student = smap[faiss_id]` — treating a *vector* position as a *student* position. Two independent failures at once:

- **Wrong identity.** FAISS ids 0, 1, 2 are all the first student's sub-centres. A positional read returns students 0, 1 and 2 — three different people. Two of every three hits named the wrong person, at full confidence.
- **Silent truncation.** Every id `>= 337` — **674 of 1011 positions, 67% of the index** — failed the `idx >= len(smap)` guard and was skipped. Most of the enrolled population was unfindable.

### Measurement

Vectors were taken straight out of the index and used as queries, so the correct answer is known exactly. 360 queries:

| | old positional lookup | fixed |
|---|---|---|
| correct student | **1** | **360** |
| **wrong student, full confidence** | **336** | 0 |
| silently dropped | 23 | 0 |
| accuracy | **0.3%** | **100%** |

### Why this mattered for the plan

Both planning documents instructed: *"switch section recognition to query the Master FAISS Index first."* Followed literally, that would have routed every attendance decision through a lookup that was **99.7% wrong** — replacing a false-positive risk with guaranteed misidentification.

The mapping had to be fixed *before* the architecture could change.

### Fix

New `_build_master_vector_owners()` constructs a true `faiss_id → student` map from each student's `embedding_indices`, and `search_master_faiss()` collapses sub-centres per student keeping the best score (three vectors of one face are one identity, not three candidates — otherwise a single student fills the entire top-k).

`build_section_index_from_master` already handled this correctly for *section* indices, and its comment documents this exact bug class. The master path had simply never received the same fix.

---

## 4. Defect 3 — the section check could never fail

### The mechanism

A section-scoped FAISS index contains only that section's students. It cannot answer *"who is this?"* — only *"which member of this section is nearest?"* — and it answers that even for a face belonging to nobody in the room. Any visitor, any student from another section, any face on a poster returned the closest section member.

The membership check that followed was **tautological**: the candidate came from a section-only index, so `is_member` was true by construction. The check looked like protection and provided none.

### Measured impact — honestly

The mechanism is real, but the practical risk depends entirely on the confidence gate. 40 genuine AIML-3-A faces, each scanned into section AIML-3-D:

| gate | out-of-section faces falsely marked present |
|---|---|
| **0.25** — *the value this system previously shipped with* | **40 of 40 (100%)** |
| 0.35 | 17 of 40 |
| 0.40 | 3 of 40 |
| 0.45 | 0 of 40 |
| **0.50** — current default | **0 of 40** |

Impostor score distribution: min 0.271 · median 0.344 · p90 0.396 · **max 0.430**.

**At today's threshold there were zero false marks**, with 0.070 of headroom. The vulnerability was genuine and catastrophic at the historical 0.25 setting; the only thing standing between the old design and mass false attendance was a threshold constant. Classroom faces (42px median) score far lower than these clean portraits, which narrows that margin further in real use.

### Fix — architectural, not a tuned constant

Identity is now resolved **globally** first, then authorised against the roster. A wrong-section face can no longer be marked *regardless of the threshold*, because the identity being checked was determined independently of the section. The membership check finally means something.

---

## 5. End-to-end data flow (as implemented)

```mermaid
sequenceDiagram
    autonumber
    participant FE as SectionAttendanceScanner
    participant API as recognize_section_attendance
    participant M as SCRFD + ArcFace (ONNX)
    participant F as Master FAISS (global)
    participant DB as PostgreSQL

    FE->>API: POST .../{section_id}/attendance/recognize<br/>{ images[], session_id, lat, lon }
    API->>API: geofence check · resolve open session · batch cap (12)

    rect rgb(240,244,255)
    note right of API: PASS 1 — identity only, no writes
    loop each photo
        API->>M: detect(conf 0.3) → boxes + 5 keypoints
        API->>M: align_face → 112×112
        API->>M: get_embedding → 512-D L2-normed
        API->>F: search_master_faiss(top_k=1) — ALL students
        F-->>API: true identity + cosine similarity
    end
    API->>API: gate at MIN_CONFIDENCE, then aggregate<br/>per student, keeping PEAK confidence
    end

    rect rgb(255,248,240)
    note right of API: PASS 2 — authorisation
    API->>DB: SELECT ... WHERE id = ANY(:ids) AND is_active
    DB-->>API: roster rows
    API->>API: dept/year/section match?<br/>yes → to_mark · no → wrong_section (never written)
    end

    rect rgb(240,255,244)
    note right of API: PASS 3 — one write
    API->>DB: INSERT ... FROM UNNEST(ids[], confidences[])<br/>ON CONFLICT (student_id, session_id) DO UPDATE<br/>face_confidence = GREATEST(existing, new)
    end

    API-->>FE: photos_processed · total_faces_detected ·<br/>marked[] · wrong_section[] · results[] (bboxes)
    FE->>FE: thumbnails + per-photo face counts + summary
```

### The three-pass structure is deliberate

Identity resolution, authorisation and persistence are kept strictly separate. Interleaving them is exactly how the old code ended up with a membership check that could not fail — it authorised a candidate that had already been constrained to the section.

---

## 6. Changes by file

### `services/app/services/faiss/section_faiss.py` (+216 / −)

| Symbol | Change |
|---|---|
| `_build_master_vector_owners()` | **New.** Builds `faiss_id → student` from `embedding_indices`. Returns `ntotal`-length list. |
| `search_master_faiss()` | **New.** Global identity resolution. Over-fetches `max(top_k*6, 30)` because sub-centres collapse. Returns `student_id, student_name, department, year, section, distance, rank`. |
| `_search_master_with_section_filter()` | **Rewritten** to delegate to `search_master_faiss`. Docstring now warns that a section filter is *not* an authorisation check. |

`distance` is inner product on L2-normalised vectors — i.e. cosine similarity, higher is better — matching what `search_in_section` already returned.

### `services/app/api/routers/attendance/section_attendance_routes.py` (+594 / −)

- Decorator/handler binding repaired.
- `RecognizeRequest` gains `images: list[str]`; `image: str` retained (edge scripts and the mobile bridge already post it — breaking them to add a list would be a gratuitous API break).
- `collect_images()` merges both fields and drops duplicates, so a client sending both does not get its first photo scanned twice.
- `MAX_IMAGES_PER_REQUEST = 12`; per-photo `MAX_FACES_PER_REQUEST = 100` keeping the largest faces.
- Three-pass body as diagrammed.
- Single bulk `UNNEST` upsert replaces per-student `INSERT`s.
- One audit log per scan, not per face.

**Response contract:**

```jsonc
{
  "status": "marked",              // marked | wrong_section | low_confidence | not_recognized
  "photos_processed": 3,
  "total_faces_detected": 41,
  "marked_count": 28,
  "wrong_section_count": 2,
  "unknown_count": 0,
  "photos":  [ { "photo_index": 0, "faces_detected": 17 } ],
  "marked": [ { "student_id", "student_name", "confidence", "seen_in_photos": [0,2] } ],
  "wrong_section": [ { "student_id", "student_name", "student_section", "message" } ],
  "results": [ { "photo_index", "face_index", "bbox": [x,y,w,h], "status" } ],
  "student_id": "...", "student_name": "...", "confidence": 0.94   // legacy
}
```

Two deliberate choices:

- **`low_confidence` never names the candidate.** Below the gate the identity is not trustworthy, and showing a name invites a human to "confirm" a guess.
- **Legacy fields describe the best *marked* student**, not `results[0]`. The old code returned whatever face happened to be first — routinely a `not_recognized` entry with a null name, even on a scan that had successfully marked people.

### `frontend/src/components/camera/SectionAttendanceScanner.tsx` (+476 / −)

- `multiple` file input; non-images and >10MB files skipped **with a toast** rather than silently.
- Over-12 selection truncated **and reported** — a teacher who picked 20 needs to know only 12 were scanned.
- `event.target.value = ''` after read, so re-selecting the same files after a failure still fires a change event.
- Thumbnail grid with a **per-photo face-count badge**, so a photo that contributed nothing is visibly distinct from one that did.
- Aggregated summary: Photos · Faces found · Marked present · Wrong section.
- Out-of-section students listed **by name with their real section** — otherwise a protection event is indistinguishable from a recognition failure.
- Object URLs revoked on replace *and* on unmount.

### `frontend/src/components/camera/CameraCapture.tsx` (+106 / −)

- `grabFrame()` extracted; `captureImage` unchanged in behaviour.
- **Burst mode:** 3 frames at 1200 ms spacing, with progress. The gap is the point — someone blinking or occluded in one frame is usually clear in the next, which is what cross-photo aggregation needs. Frames are buffered by the scanner and submitted as **one** batch; sending them separately would defeat peak-confidence dedup.
- New `onBurstFrame` prop is optional and falls back to `onCapture`, so existing callers keep working.

---

## 7. Test suite — `tests/test_section_attendance_e2e.py` (554 lines)

Runs against a **live stack**, not mocks. Every defect above lived in the seams between components; a stubbed recogniser or fake index would have caught none of them. Skips cleanly when the stack is down, so it is CI-safe.

```bash
docker compose up -d
pytest tests/test_section_attendance_e2e.py -v
```

| Test | Asserts |
|---|---|
| `test_recognize_route_is_bound_to_the_handler` | operationId, request body present, params == `{section_id}`, `images` + `image` in schema |
| `test_rejects_empty_payload` | 422 with no image |
| `test_rejects_oversized_batch` | 13 **distinct** photos → 422 |
| **(a)** `test_single_photo_in_section_marks_present` | marked + **DB row exists** |
| **(b)** `test_out_of_section_student_is_rejected_and_never_written` | `marked_count == 0`, flagged, correct home section, **zero new DB rows** |
| **(c)** `test_multi_photo_batch_dedupes_across_photos` | one record per identity, peak confidence, `seen_in_photos` |
| `test_multi_photo_batch_marks_several_distinct_students` | no duplicates; every marked student present in DB |
| **(d)** `test_mixed_section_batch_marks_only_target_section` | in-section marked, out-of-section flagged and **absent from DB** |
| `test_master_search_resolves_own_enrolled_vectors` | every enrolled vector resolves to its owner; no unowned positions |
| `test_master_search_collapses_subcentres_into_one_identity` | `top_k` counts students, not vectors |

**Result: 10 passed.**

Sessions are created by the fixture rather than requiring an operator to start one by hand — a suite that needs manual setup is a suite that gets permanently skipped, which is how two frontend specs in this repo went a full development cycle without ever executing.

### Live proof

```
Photo: 231FA18001_DUMPALA_MAANYA.png (AIML-3-A)

→ scanned into AIML-3-A
  status marked · faces 1 · marked_count 1
  ('231FA18001', 'DUMPALA MAANYA', 0.939)

→ same photo scanned into AIML-3-D
  status wrong_section · marked_count 0
  flagged: 231FA18001 DUMPALA MAANYA | belongs to AIML-3-A | conf 0.939
```

Correct identity, correct home section, correctly refused. For comparison, the old section-index search returned **`KAPARAPU VARSHINI` (231FA18245)** — a different student, from AIML-3-D — for that same face.

---

## 8. Verification

| Gate | Result |
|---|---|
| `pytest tests/` (backend) | **496 passed**, 3 skipped, 1 pre-existing failure |
| `pytest tests/test_section_attendance_e2e.py` | **10 passed** |
| Playwright E2E (frontend) | **28 passed**, 0 failed, 5 skipped |
| `tsc --noEmit` | clean |
| `eslint` | **0 errors** (802 pre-existing raw-colour warnings) |
| `vite build` | pass |
| `verify:styles` | all token utilities emit CSS |
| `docker compose ps` | **7/7 healthy** |

**Pre-existing failure, unrelated to this work:** `test_phase_j_b3_docs.py::test_backend_audit_report_exists` asserts `BACKEND_AUDIT_REPORT.md` exists. That file was deliberately untracked in commit `4545fdc` ("remove report markdown files from git tracking") and the test was never updated. Fix is either restoring the file or dropping the assertion — a decision, not a defect, so it was left alone.

`verify:styles` also caught two invented Tailwind classes during this work (`bg-warn-soft`, `border-warn-line`). The real token group is `attention`, not `warn`. They compiled, linted and built green while emitting **zero CSS** — which is exactly why that guard exists.

---

## 9. Design decisions worth challenging

**Global search costs more than section search.** Each face is now compared against 1011 vectors instead of ~200. On the current bundle this is negligible, but it grows with total enrolment rather than with class size. At institution scale, an `IndexIVFFlat` or an HNSW `efSearch` tune would be the next step — not a return to section indices, which cannot answer the identity question at all.

**Section indices are still built and still used.** `search_in_section` remains for callers that legitimately want a section-restricted answer. It is no longer on the attendance path, and its docstring now says why it must not be.

**Recall is unchanged, and remains the real limitation.** The existing threshold comment records that at 42px median face size there is no clean genuine/impostor split — the gate trades false positives for false negatives, and 0.50 deliberately favours precision. This work fixed *correctness of identity* and *authorisation*; it did not and cannot fix recall. **Better recall needs larger faces — capture resolution — not a lower gate.**

**`unknown_count`** reports faces recognised against the FAISS bundle but absent or inactive in the database. These are never marked: the roster, not the index, is the authority on who is currently a student. A non-zero value here means the bundle and the database have drifted.

---

## 10. Open items

- **Bundle/DB drift** has no monitor. `unknown_count` surfaces it per scan but nothing aggregates it.
- **`/attendance/today` returns one row per (student, session)**, so a section with two sessions in a day returns each student twice. Correct per-session, but easy to misread as duplicates — the test helper resolves to the latest `marked_at`.
- **The threshold is a single global constant.** Per-section or per-capture-device calibration would fit the measured score spread better than one number.
- **Confidence gate vs. classroom reality** — the 0.070 headroom measured here is on clean enrolment portraits. It has not been measured on live classroom captures at the new global-search path.
