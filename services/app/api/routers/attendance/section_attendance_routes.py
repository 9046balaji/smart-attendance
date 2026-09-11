"""
Section-scoped Attendance Routes

Handles attendance marking with section validation to ensure
attendance is only marked for students in the current section.
"""

import logging
import math
from datetime import datetime

from app.core.database import get_db
from app.core.security import require_role, write_audit_log
from app.services.faiss.section_faiss import search_in_section
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Section Attendance"])

# ── Campus geofence ────────────────────────────────────────────────────────────
GEOFENCE_RADIUS_METERS = 150

# Authorised campus anchor points as (latitude, longitude) pairs
CAMPUS_LOCATIONS: list[tuple[float, float]] = [
    (16.232381113047342, 80.54866841967524),
    (16.23326820421903, 80.54832393530162),
    (16.230727479197988, 80.55052741129848),
    (16.233406130074854, 80.55091310886696),
    (16.2326263795635, 80.55036652219601),
]

_EARTH_RADIUS_M = 6_371_000.0
# MI-6 fix: expanded alias map to cover all known VFSTR department codes.
# Frontend may send various forms; this normalises them to the canonical DB code.
# Add entries as new department codes are discovered from enrollment data.
_DEPARTMENT_ALIASES = {
    "AIANDML": "AIML",
    "AI&ML": "AIML",
    "AI_ML": "AIML",
    "AIML": "AIML",
    "CSE": "CSE",
    "CSBS": "CSBS",
    "CS": "CSE",
    "ECE": "ECE",
    "EEE": "EEE",
    "MECH": "MECH",
    "CIVIL": "CIVIL",
    "IT": "IT",
    "DS": "DS",
    "CSD": "CSD",
    "CSM": "CSM",
    "IOT": "IOT",
    "AIDS": "AIDS",
}


def _batch_year_to_study_year(admission_year: int) -> int:
    """
    Compute current study year from admission year.
    VFSTR academic year starts in July (month >= 7 → new academic year).
    """
    today = datetime.date.today()
    # Academic year: July of current year to June of next year
    academic_year_start = today.year if today.month >= 7 else today.year - 1
    study_year = academic_year_start - admission_year + 1
    return max(1, min(4, study_year))


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two WGS-84 coordinates."""
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return _EARTH_RADIUS_M * 2 * math.asin(math.sqrt(a))


def _is_within_campus(lat: float, lon: float) -> bool:
    """Return True when coordinates are within GEOFENCE_RADIUS_METERS of any campus anchor."""
    return any(
        _haversine_meters(lat, lon, a_lat, a_lon) <= GEOFENCE_RADIUS_METERS
        for a_lat, a_lon in CAMPUS_LOCATIONS
    )


def _nearest_campus_meters(lat: float, lon: float) -> float:
    """Distance in metres to the nearest campus anchor."""
    return min(
        _haversine_meters(lat, lon, a_lat, a_lon) for a_lat, a_lon in CAMPUS_LOCATIONS
    )


def _canonicalize_section_id(section_id: str) -> str:
    parts = [part.strip() for part in section_id.split("-") if part.strip()]
    if not parts:
        return section_id

    department_raw = parts[0].upper()
    department = _DEPARTMENT_ALIASES.get(department_raw, department_raw)
    if department_raw not in _DEPARTMENT_ALIASES:
        logger.warning(
            "_canonicalize_section_id: unknown department code '%s' — passing through unchanged. "
            "Add to _DEPARTMENT_ALIASES if this is a valid VFSTR department.",
            department_raw,
        )

    if len(parts) >= 3:
        year_token = parts[1]
        section = "-".join(parts[2:]).upper()
        if year_token.isdigit():
            year_value = int(year_token)
            # Check if this looks like an admission year (2020-2030) before converting
            if 2020 <= year_value <= 2030:
                year_value = _batch_year_to_study_year(year_value)
            return f"{department}-{year_value}-{section}"
        return f"{department}-{year_token.upper()}-{section}"

    if len(parts) == 2:
        return f"{department}-{parts[1].upper()}"

    return department


# ── Request models ────────────────────────────────────────────────────────────


class SectionMarkRequest(BaseModel):
    """Payload for manually marking a student present in a section."""

    student_id: str
    session_id: str | None = None  # UUID string; will look up active session if omitted
    confidence: float | None = None


class RecognizeRequest(BaseModel):
    """Payload for face-recognition-based attendance in a section.

    Accepts either a single `image` or a list of `images`. A classroom is rarely
    covered by one frame — faces at the back are too small to embed and people
    are occluded by the row in front — so faculty shoot several angles. Both
    fields are kept because edge scripts and the mobile bridge already post
    `image`, and breaking them to add a list would be a gratuitous API break.
    """

    image: str | None = None  # legacy single base64 JPEG/PNG (may be a data URL)
    images: list[str] = Field(default_factory=list)  # multi-photo batch
    session_id: str | None = None  # UUID string; will look up active session if omitted
    section_id: str | None = None  # optional echo of path param
    latitude: float | None = None  # device latitude for geofence validation
    longitude: float | None = None  # device longitude for geofence validation

    def collect_images(self) -> list[str]:
        """Return every supplied image, `images` first, without duplicates.

        A client that sends both fields (for example one that adds `images` but
        leaves the old `image` assignment in place) would otherwise have its
        first photo processed twice, inflating the face count.
        """
        out: list[str] = []
        seen: set[int] = set()
        for candidate in [*self.images, self.image]:
            if not candidate:
                continue
            key = hash(candidate)
            if key in seen:
                continue
            seen.add(key)
            out.append(candidate)
        return out


# ── Helper ────────────────────────────────────────────────────────────────────


def _parse_section(section_id: str):
    """Return (department, year_or_None, section) from 'DEPT-YEAR-SEC' or 'DEPT-SEC'."""
    parts = _canonicalize_section_id(section_id).split("-")
    if len(parts) >= 3:
        dept = parts[0]
        year = int(parts[1]) if parts[1].isdigit() else None
        sec = "-".join(parts[2:])
    else:
        dept = parts[0]
        year = None
        sec = parts[1] if len(parts) > 1 else None
    return dept, year, sec


async def _resolve_department_id(db, department_code: str) -> int | None:
    """Return departments.id for a section code when the departments table is populated."""
    result = await db.execute(
        text(
            """
            SELECT id
            FROM departments
            WHERE code = :department_code OR name = :department_code
            ORDER BY id
            LIMIT 1
            """
        ),
        {"department_code": department_code},
    )
    row = result.mappings().first()
    return int(row["id"]) if row else None


async def _resolve_session(
    db, section_id: str, provided_session_id: str | None
) -> str | None:
    """
    Return a valid sessions.id UUID string:
    - If provided_session_id is given, validate it exists and is open, then return it.
    - Otherwise, look up the most-recently-started open session whose timetable slot
      matches this section_id.  Returns None if none found.
    """
    if provided_session_id:
        row = await db.execute(
            text("SELECT id FROM sessions WHERE id = :sid AND ended_at IS NULL"),
            {"sid": provided_session_id},
        )
        if not row.mappings().first():
            raise HTTPException(
                status_code=404,
                detail=f"Session '{provided_session_id}' not found or already ended.",
            )
        return provided_session_id

    dept, year, sec = _parse_section(section_id)
    department_id = await _resolve_department_id(db, dept)

    if department_id is not None:
        result = await db.execute(
            text(
                """
                SELECT s.id
                FROM sessions s
                WHERE s.department_id = :department_id
                  AND (CAST(:year AS INTEGER) IS NULL OR s.year = CAST(:year AS INTEGER))
                  AND s.section = :sec
                  AND s.ended_at IS NULL
                ORDER BY s.started_at DESC
                LIMIT 1
            """
            ),
            {"department_id": department_id, "year": year, "sec": sec},
        )
    else:
        result = await db.execute(
            text(
                """
                SELECT s.id
                FROM sessions s
                WHERE s.department_id IS NULL
                  AND (CAST(:year AS INTEGER) IS NULL OR s.year = CAST(:year AS INTEGER))
                  AND s.section = :sec
                  AND s.ended_at IS NULL
                ORDER BY s.started_at DESC
                LIMIT 1
            """
            ),
            {"year": year, "sec": sec},
        )

    row = result.mappings().first()
    return str(row["id"]) if row else None


@router.post("/api/v1/sections/{section_id}/attendance/mark")
async def mark_section_attendance(
    section_id: str,
    body: SectionMarkRequest,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Mark attendance for a student in a specific section.

    Validates that the student belongs to the section before marking.
    If session_id is omitted the currently-open session for the section is used.
    """
    department, year, section = _parse_section(section_id)

    # Resolve session
    session_id = await _resolve_session(db, section_id, body.session_id)
    if not session_id:
        raise HTTPException(
            status_code=404,
            detail="No active session found for this section. Start a session first.",
        )

    # Verify student belongs to section
    result = await db.execute(
        text(
            """
            SELECT id, name, department, year, section
            FROM students
            WHERE id = :id AND is_active = TRUE
        """
        ),
        {"id": body.student_id},
    )
    student_row = result.mappings().first()

    if not student_row:
        raise HTTPException(
            status_code=404, detail=f"Student '{body.student_id}' not found"
        )

    # Validate section membership
    dept_match = department == student_row["department"]
    year_match = year is None or year == student_row["year"]
    section_match = section == student_row["section"]

    if not (dept_match and year_match and section_match):
        raise HTTPException(
            status_code=403,
            detail=(
                f"Student {body.student_id} belongs to section "
                f"{student_row['department']}-{student_row['year']}-{student_row['section']}, "
                f"not {section_id}"
            ),
        )

    # Upsert attendance record
    await db.execute(
        text(
            """
            INSERT INTO attendance_records (
                student_id, session_id, status,
                marked_via, face_confidence, marked_at
            )
            VALUES (
                :student_id, CAST(:session_id AS uuid), 'present',
                'manual', :confidence, NOW()
            )
            ON CONFLICT (student_id, session_id) DO UPDATE SET
                status = 'present',
                marked_via = 'manual',
                face_confidence = GREATEST(
                    COALESCE(attendance_records.face_confidence, 0),
                    COALESCE(EXCLUDED.face_confidence, 0)
                ),
                marked_at = NOW()
        """
        ),
        {
            "student_id": body.student_id,
            "session_id": session_id,
            "confidence": body.confidence,
        },
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "section_attendance_mark",
        "attendance",
        resource_id=body.student_id,
        details={"section_id": section_id, "session_id": session_id},
        request=None,
    )

    return {
        "status": "marked",
        "student_id": body.student_id,
        "student_name": student_row["name"],
        "section_id": section_id,
        "session_id": session_id,
        "confidence": body.confidence,
    }


@router.post("/api/v1/sections/{section_id}/attendance/verify")
async def verify_section_attendance(
    section_id: str,
    student_id: str,
    session_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Verify if a student has attendance in a section for a session.

    Returns attendance status and section membership info.
    """
    # Verify student belongs to section
    result = await db.execute(
        text(
            """
            SELECT id, name, department, year, section 
            FROM students 
            WHERE id = :id AND is_active = TRUE
        """
        ),
        {"id": student_id},
    )
    student_row = result.mappings().first()

    if not student_row:
        return {
            "valid": False,
            "student_id": student_id,
            "message": "Student not found",
        }

    expected_dept, expected_year, expected_sec = _parse_section(section_id)

    actual_dept = student_row["department"]
    actual_year = student_row["year"]
    actual_section = student_row["section"]

    is_member = (
        expected_dept == actual_dept
        and (expected_year is None or expected_year == actual_year)
        and expected_sec == actual_section
    )

    # Check attendance
    attendance_result = await db.execute(
        text(
            """
            SELECT id, status, face_confidence, marked_at, marked_via
            FROM attendance_records
            WHERE student_id = :student_id AND session_id = CAST(:session_id AS uuid)
        """
        ),
        {"student_id": student_id, "session_id": session_id},
    )
    attendance_row = attendance_result.mappings().first()

    return {
        "valid": is_member,
        "student_id": student_id,
        "student_name": student_row["name"],
        "section_id": section_id,
        "student_section": (
            f"{actual_dept}-{actual_year}-{actual_section}"
            if actual_year
            else f"{actual_dept}-{actual_section}"
        ),
        "matches_section": is_member,
        "has_attendance": attendance_row is not None,
        "attendance_status": attendance_row["status"] if attendance_row else None,
        "attendance_confidence": (
            attendance_row["face_confidence"] if attendance_row else None
        ),
        "marked_via": attendance_row["marked_via"] if attendance_row else None,
    }


def _face_bbox_xywh(face) -> list[int] | None:
    """Return a detected face's box as [x, y, width, height] in image pixels.

    The detector emits either a mapping with a "bbox" key or a bare sequence,
    and in both cases the box is [x1, y1, x2, y2]. Returns None rather than a
    guess when neither shape is present, so the client can tell "no box" from
    "box at the origin".

    NOTE: this helper must stay ABOVE the @router.post decorator below. It was
    once defined between that decorator and its handler, which silently bound
    the recognize route to this function — the endpoint advertised a `face`
    query parameter, took no request body, and never marked anyone present.
    """
    raw = None
    if isinstance(face, dict):
        raw = face.get("bbox")
    elif hasattr(face, "__len__") and len(face) >= 4:
        raw = face[:4]
    if raw is None or len(raw) < 4:
        return None
    x1, y1, x2, y2 = (float(v) for v in raw[:4])
    return [int(x1), int(y1), int(max(0.0, x2 - x1)), int(max(0.0, y2 - y1))]


@router.post("/api/v1/sections/{section_id}/attendance/recognize")
async def recognize_section_attendance(
    section_id: str,
    body: RecognizeRequest,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Recognize students across one or more photos and mark section attendance.

    Flow:
    1. Validate geolocation (if coordinates supplied, device must be on campus)
    2. Resolve the active session for the section
    3. For every supplied photo: decode, detect faces, align, embed
    4. Resolve each face's TRUE identity against the GLOBAL master index
    5. Aggregate across photos, keeping each student's peak confidence
    6. Authorise: mark only students whose DB record is in this section; anyone
       else is reported as `wrong_section` and never written to the database
    7. Bulk-upsert the authorised students in one statement

    On step 4 — why global, not section-scoped:

    This endpoint used to search a FAISS index built from this section alone.
    Such an index cannot answer "who is this?", only "which member of this
    section is nearest?", and it answers that even for a face belonging to
    nobody in the room. Any visitor, any student from another section, any
    poster on the wall returned the closest section member, and if that score
    cleared the threshold an innocent student was marked present without ever
    being in the building.

    The section membership check that followed could not catch it: the candidate
    came from a section-only index, so `is_member` was tautologically true. The
    check only appeared to protect the endpoint.

    Resolving identity globally first makes the membership check meaningful — it
    is now comparing an independently-determined identity against the roster,
    which is what authorisation means.
    """
    from base64 import b64decode

    import cv2
    import numpy as np
    from app.services.enrollment.enrollment import _get_models
    from app.services.faiss.section_faiss import search_master_faiss
    from app.utils.face_align import align_face

    canonical_section_id = _canonicalize_section_id(section_id)

    # ── Auto-sync section FAISS index if missing ────────────────────────────
    import asyncio as _asyncio

    from app.services.faiss.section_faiss import build_section_index_from_master, section_exists

    if not section_exists(canonical_section_id):
        logger.info(
            "Section index missing for '%s' — auto-building in background",
            canonical_section_id,
        )
        loop = _asyncio.get_event_loop()
        loop.run_in_executor(
            None, build_section_index_from_master, canonical_section_id
        )

    # ── Geofence check (only when coordinates are supplied) ─────────────────────────
    if body.latitude is not None and body.longitude is not None:
        if not _is_within_campus(body.latitude, body.longitude):
            distance_m = _nearest_campus_meters(body.latitude, body.longitude)
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Location verification failed: device is {distance_m:.0f} m from campus. "
                    f"Must be within {GEOFENCE_RADIUS_METERS} m of an authorised campus location."
                ),
            )

    # ── Resolve session FIRST (before any image processing) ─────────────────
    session_id = await _resolve_session(db, canonical_section_id, body.session_id)
    if not session_id:
        raise HTTPException(
            status_code=404,
            detail="No active session found for this section. Please start a session first.",
        )

    # Minimum cosine-similarity to mark a student present (IndexFlatIP inner product
    # on L2-normed w600k_r50 vectors). Overridable via SECTION_RECOGNIZE_MIN_CONFIDENCE.
    #
    # Was 0.25, which is a false-attendance hazard on this camera quality. Measured on
    # the 20 AIML-3-D classroom photos (333 faces, w600k_r50 + section index):
    #   0.25 -> 88 faces marked (26%)   <- almost all noise (cosine p50 0.181)
    #   0.45 -> 17 (5%)                  a clean enrolled portrait scores ~0.64
    #   0.50 -> 13 (3%)                  Phase-1 impostors (good faces) peaked at 0.496
    #   0.65 ->  1 (0%)
    # There is no clean genuine/impostor split at 42px median face size, so the gate
    # trades false positives for false negatives. For attendance INTEGRITY we default
    # to precision: 0.50 excludes the noise flood and admits only strong matches.
    # Real recall requires larger faces (capture resolution), not a lower gate.
    import os as _os
    MIN_CONFIDENCE = float(_os.getenv("SECTION_RECOGNIZE_MIN_CONFIDENCE", "0.50"))

    # ── Collect the batch ─────────────────────────────────────────────────────
    raw_images = body.collect_images()
    if not raw_images:
        raise HTTPException(
            status_code=422, detail="No image supplied. Send `image` or `images`."
        )

    # A hard ceiling on the batch. Each photo costs a full detect+embed pass, and
    # this handler is synchronous inside the request; without a cap a client
    # could hold a worker for minutes.
    MAX_IMAGES_PER_REQUEST = 12
    if len(raw_images) > MAX_IMAGES_PER_REQUEST:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Too many photos ({len(raw_images)}). "
                f"Send at most {MAX_IMAGES_PER_REQUEST} per scan."
            ),
        )

    def _decode(image_b64: str):
        if image_b64.startswith("data:image"):
            image_b64 = image_b64.split(",", 1)[1]
        try:
            nparr = np.frombuffer(b64decode(image_b64), np.uint8)
            return cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        except Exception:
            return None

    detector, recognizer = _get_models()

    MAX_FACES_PER_REQUEST = 100

    def face_area(f):
        bbox = f.get("bbox", f[:4] if hasattr(f, "__len__") else [0, 0, 1, 1])
        return (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])

    # ── Pass 1: detect, embed and resolve identity across every photo ─────────
    #
    # Nothing is written to the database in this pass. Identity resolution and
    # authorisation are kept strictly apart: first work out who is in the
    # photos, then decide who is allowed to be marked. Interleaving them is how
    # the previous version ended up with a membership check that could not fail.
    scan_details: list[dict] = []
    errors: list[str] = []
    photos: list[dict] = []
    total_faces = 0

    # student_id -> best observation of that student anywhere in the batch
    aggregated: dict[str, dict] = {}

    for photo_index, image_b64 in enumerate(raw_images):
        image = _decode(image_b64)
        if image is None:
            errors.append(f"Photo {photo_index}: could not decode image data.")
            photos.append(
                {
                    "photo_index": photo_index,
                    "faces_detected": 0,
                    "error": "decode_failed",
                }
            )
            continue

        try:
            faces = detector.detect(image, conf_threshold=0.3, nms_threshold=0.3)
        except Exception as e:
            logger.exception("Detection failed on photo %d", photo_index)
            errors.append(f"Photo {photo_index}: detection failed ({e!s})")
            photos.append(
                {
                    "photo_index": photo_index,
                    "faces_detected": 0,
                    "error": "detect_failed",
                }
            )
            continue

        # Cap per photo, keeping the largest faces: a face too small to embed
        # reliably is also the one least likely to be a real classroom subject.
        if len(faces) > MAX_FACES_PER_REQUEST:
            logger.warning(
                "Photo %d: detected %d faces — capping to %d",
                photo_index,
                len(faces),
                MAX_FACES_PER_REQUEST,
            )
            faces = sorted(faces, key=face_area, reverse=True)[:MAX_FACES_PER_REQUEST]

        photos.append({"photo_index": photo_index, "faces_detected": len(faces)})
        total_faces += len(faces)

        for face_index, face in enumerate(faces):
            # The detector already knows where each face is; the response simply
            # never carried it, so the UI could not draw a detection overlay
            # without inventing coordinates. Surfaced as [x, y, w, h] in source-
            # image pixels so the client can scale it to whatever size it renders
            # the frame at.
            face_bbox = _face_bbox_xywh(face)
            detail = {
                "photo_index": photo_index,
                "face_index": face_index,
                "bbox": face_bbox,
            }
            try:
                aligned = align_face(image, face)
                embedding = recognizer.get_embedding(aligned)

                # GLOBAL identity resolution — see the docstring. top_k=1 is the
                # true nearest identity across every enrolled student, not the
                # nearest member of this section.
                matches = search_master_faiss(embedding, top_k=1)

                if not matches:
                    detail.update(
                        {
                            "status": "not_recognized",
                            "message": "No matching student found.",
                        }
                    )
                    scan_details.append(detail)
                    continue

                top = matches[0]
                confidence = float(top["distance"])

                if confidence < MIN_CONFIDENCE:
                    # Deliberately does not name the low-confidence candidate.
                    # Below the gate the identity is not trustworthy, and showing
                    # a name invites a human to "confirm" a guess.
                    detail.update(
                        {
                            "status": "low_confidence",
                            "confidence": confidence,
                            "message": f"Confidence too low ({confidence:.2f}).",
                        }
                    )
                    scan_details.append(detail)
                    continue

                student_id = top["student_id"]
                detail.update(
                    {
                        "status": "recognized",
                        "student_id": student_id,
                        "student_name": top["student_name"],
                        "confidence": confidence,
                    }
                )
                scan_details.append(detail)

                # Cross-photo aggregation: one identity, best evidence. A student
                # photographed four times is one attendance record, and the
                # confidence we keep is their clearest shot.
                prior = aggregated.get(student_id)
                seen = prior["seen_in_photos"] if prior else set()
                if prior is None or confidence > prior["confidence"]:
                    aggregated[student_id] = {
                        "student_id": student_id,
                        "student_name": top["student_name"],
                        "confidence": confidence,
                        "photo_index": photo_index,
                        "face_index": face_index,
                        "seen_in_photos": seen,
                    }
                aggregated[student_id]["seen_in_photos"].add(photo_index)

            except Exception as e:
                logger.exception(
                    "Error processing photo %d face %d", photo_index, face_index
                )
                errors.append(f"Photo {photo_index} face {face_index}: {e!s}")
                detail.update({"status": "error", "message": str(e)})
                scan_details.append(detail)

    if total_faces == 0 and not errors:
        raise HTTPException(
            status_code=422, detail="No face detected in the supplied photo(s)."
        )

    # ── Pass 2: authorise each resolved identity against the section roster ───
    expected_dept, expected_year, expected_sec = _parse_section(canonical_section_id)

    to_mark: list[dict] = []
    wrong_section: list[dict] = []
    unknown_students: list[dict] = []

    if aggregated:
        # One query for the whole batch rather than one per student.
        res = await db.execute(
            text(
                """
                SELECT id, name, department, year, section
                FROM students
                WHERE id = ANY(:ids) AND is_active = TRUE
                """
            ),
            {"ids": list(aggregated.keys())},
        )
        roster = {r["id"]: r for r in res.mappings().all()}
    else:
        roster = {}

    for student_id, obs in aggregated.items():
        student_row = roster.get(student_id)
        if not student_row:
            # Recognised against the FAISS bundle but absent (or inactive) in the
            # database. Never marked — the roster, not the index, is the
            # authority on who is currently a student.
            unknown_students.append({**obs, "status": "unknown_student"})
            continue

        actual_dept = student_row["department"]
        actual_year = student_row["year"]
        actual_sec = student_row["section"]

        dept_match = expected_dept == actual_dept
        year_match = expected_year is None or expected_year == actual_year
        sec_match = expected_sec == actual_sec

        if dept_match and year_match and sec_match:
            to_mark.append({**obs, "student_name": student_row["name"]})
        else:
            wrong_section.append(
                {
                    **obs,
                    "student_name": student_row["name"],
                    "student_section": f"{actual_dept}-{actual_year}-{actual_sec}",
                    "message": f"Belongs to {actual_dept}-{actual_year}-{actual_sec}.",
                }
            )

    # ── Pass 3: one bulk upsert for everyone authorised ──────────────────────
    if to_mark:
        await db.execute(
            text(
                """
                INSERT INTO attendance_records (
                    student_id, session_id, status,
                    marked_via, face_confidence, marked_at
                )
                SELECT
                    x.student_id, CAST(:session_id AS uuid), 'present',
                    'face_recognition', x.confidence, NOW()
                FROM UNNEST(
                    CAST(:student_ids AS text[]),
                    CAST(:confidences AS real[])
                ) AS x(student_id, confidence)
                ON CONFLICT (student_id, session_id) DO UPDATE SET
                    status = 'present',
                    marked_via = 'face_recognition',
                    face_confidence = GREATEST(
                        COALESCE(attendance_records.face_confidence, 0),
                        COALESCE(EXCLUDED.face_confidence, 0)
                    ),
                    marked_at = NOW()
                """
            ),
            {
                "session_id": session_id,
                "student_ids": [m["student_id"] for m in to_mark],
                "confidences": [float(m["confidence"]) for m in to_mark],
            },
        )

        await write_audit_log(
            db,
            current_user["id"],
            "section_attendance_recognize",
            "attendance",
            resource_id=canonical_section_id,
            details={
                "section_id": canonical_section_id,
                "session_id": session_id,
                "photos_processed": len(raw_images),
                "total_faces_detected": total_faces,
                "marked": [
                    {"student_id": m["student_id"], "confidence": m["confidence"]}
                    for m in to_mark
                ],
                "wrong_section": [w["student_id"] for w in wrong_section],
            },
            request=None,
        )

    marked_count = len(to_mark)

    await db.commit()

    # ── Response ─────────────────────────────────────────────────────────────
    #
    # `results` is per-face and per-photo, so the UI can draw overlays. The
    # per-student verdicts are reported separately: a student seen in three
    # photos is three faces but one attendance decision, and conflating the two
    # is what made the old single-image response impossible to summarise.
    marked_results = [
        {
            "student_id": m["student_id"],
            "student_name": m["student_name"],
            "confidence": m["confidence"],
            "status": "marked",
            "seen_in_photos": sorted(m["seen_in_photos"]),
        }
        for m in sorted(to_mark, key=lambda m: m["confidence"], reverse=True)
    ]
    wrong_section_results = [
        {
            "student_id": w["student_id"],
            "student_name": w["student_name"],
            "student_section": w["student_section"],
            "confidence": w["confidence"],
            "status": "wrong_section",
            "message": w["message"],
            "seen_in_photos": sorted(w["seen_in_photos"]),
        }
        for w in sorted(wrong_section, key=lambda w: w["confidence"], reverse=True)
    ]

    if marked_count > 0:
        main_status = "marked"
        who = (
            marked_results[0]["student_name"]
            if marked_count == 1
            else f"{marked_count} students"
        )
        message = f"Attendance marked for {who}."
        if wrong_section_results:
            message += (
                f" {len(wrong_section_results)} recognised face(s) belong to "
                "another section and were not marked."
            )
    elif wrong_section_results:
        main_status = "wrong_section"
        message = (
            f"{len(wrong_section_results)} recognised student(s) belong to another "
            "section. No attendance was marked."
        )
    elif any(d["status"] == "low_confidence" for d in scan_details):
        main_status = "low_confidence"
        message = "Recognition confidence too low. Please try again."
    else:
        main_status = "not_recognized"
        message = "No matching students found."

    return {
        "status": main_status,
        "message": message,
        # Aggregate batch counters
        "photos_processed": len(raw_images),
        "total_faces_detected": total_faces,
        "marked_count": marked_count,
        "wrong_section_count": len(wrong_section_results),
        "unknown_count": len(unknown_students),
        "photos": photos,
        # Per-student verdicts
        "marked": marked_results,
        "wrong_section": wrong_section_results,
        # Per-face detail, for bounding-box overlays
        "results": scan_details,
        "scan_count": total_faces,
        "section_id": canonical_section_id,
        "session_id": session_id,
        "errors": errors,
        # Legacy single-student fields. These describe the BEST MARKED student,
        # not scan_details[0] — the old code reported whatever face happened to
        # be first, which was routinely a "not_recognized" entry with a null
        # name even when the scan had successfully marked somebody.
        "student_id": marked_results[0]["student_id"] if marked_results else None,
        "student_name": marked_results[0]["student_name"] if marked_results else None,
        "confidence": marked_results[0]["confidence"] if marked_results else None,
    }


@router.get("/api/v1/sections/{section_id}/attendance/today")
async def get_section_attendance_today(
    section_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """Get today's attendance for a section."""
    from datetime import date

    department, year, section = _parse_section(section_id)
    today = date.today()

    result = await db.execute(
        text(
            """
            SELECT ar.student_id, s.name AS student_name, ar.status,
                   ar.face_confidence, ar.marked_at, ar.marked_via,
                   s.department, s.year, s.section
            FROM attendance_records ar
            JOIN students s ON s.id = ar.student_id
            JOIN sessions sess ON sess.id = ar.session_id
            WHERE s.department = :dept
              AND (CAST(:year AS INTEGER) IS NULL OR s.year = CAST(:year AS INTEGER))
              AND s.section = :section
              AND sess.started_at::date = :today
            ORDER BY s.name
        """
        ),
        {"dept": department, "year": year, "section": section, "today": today},
    )

    rows = result.mappings().all()

    return {
        "section_id": section_id,
        "date": str(today),
        "attendance": [
            {
                "student_id": r["student_id"],
                "student_name": r["student_name"],
                "status": r["status"],
                "face_confidence": r["face_confidence"],
                "marked_at": r["marked_at"].isoformat() if r["marked_at"] else None,
                "marked_via": r["marked_via"],
            }
            for r in rows
        ],
        "total_present": len([r for r in rows if r["status"] == "present"]),
        "total_students": len(rows),
    }


@router.get("/api/v1/sections/{section_id}/sessions/active")
async def get_active_session_for_section(
    section_id: str,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db=Depends(get_db),
):
    """
    Return the currently-open session for a section, or null if none.

    Useful for the frontend to auto-fill the session_id without requiring
    the staff member to copy-paste a UUID from the Sessions page.
    """
    canonical_section_id = _canonicalize_section_id(section_id)
    session_id = await _resolve_session(db, canonical_section_id, None)
    if not session_id:
        return {"session_id": None, "active": False}

    result = await db.execute(
        text(
            """
            SELECT
                sess.id,
                sess.started_at,
                sess.subject
            FROM sessions sess
            WHERE sess.id = CAST(:session_id AS uuid)
        """
        ),
        {"session_id": session_id},
    )
    row = result.mappings().first()
    if not row:
        return {"session_id": session_id, "active": True}

    return {
        "session_id": session_id,
        "active": True,
        "started_at": row["started_at"].isoformat() if row["started_at"] else None,
        "subject": row["subject"],
        "section_id": canonical_section_id,
    }
