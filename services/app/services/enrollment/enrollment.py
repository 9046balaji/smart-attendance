"""
SmartClass v2.1 — Student Enrollment & Data Pipeline module.

Implements:
    - Bulk student import from XLSX / CSV (AIML Attendance Report format)
    - Photo upload and face-embedding extraction (MobileFaceNet)
    - Dynamic FAISS index enrollment (add_with_ids for incremental updates)
    - Student search and listing with department/year/section filters

Ref: docs/08_STUDENT_ENROLLMENT_PIPELINE.md
"""

import asyncio
import hashlib
import io
import json
import logging
import os
import re
import struct
import sys
import threading

# MI-2 fix: duplicate 'import threading' removed
from pathlib import Path

import numpy as np
from app.core.config import settings
from app.core.crypto import encrypt_file
from app.core.lazy import lazy_callable, lazy_import
from app.core.model_registry import registry
from app.core.runtime import get_redis
from app.models.schemas import StudentImport
from app.services.enrollment.face_augmentation import (
    compute_quality_weighted_embedding,
    generate_enrollment_fallback_variants,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Deferred: this module is on the import path of `app.main` (routers ->
# services), so every uvicorn worker used to pay ~160 MB and ~1.7s at startup
# for cv2 + faiss + pandas + openpyxl — even a worker that never handles an
# enrollment or a spreadsheet import. The proxies import on first attribute
# access, so call sites below are unchanged. numpy stays eager: it is small
# next to these and used by nearly everything.
cv2 = lazy_import("cv2")
faiss = lazy_import("faiss")
pd = lazy_import("pandas")
load_workbook = lazy_callable("openpyxl", "load_workbook")

logger = logging.getLogger(__name__)

# ── Project paths ────────────────────────────────────────────────────────────

# Flexible project root resolution (works for both local and Docker)
_this_file = Path(__file__).resolve()
PROJECT_ROOT = _this_file.parent
for _ in range(5):
    if (PROJECT_ROOT / "src").exists() or (PROJECT_ROOT / "app").exists():
        if (PROJECT_ROOT / "src").exists():
            break
    PROJECT_ROOT = PROJECT_ROOT.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Add src to path so internal imports in src packages work
_src_path = PROJECT_ROOT / "src"
if _src_path.exists() and str(_src_path) not in sys.path:
    sys.path.insert(0, str(_src_path))

DATA_DIR = PROJECT_ROOT / "data"
PHOTOS_DIR = DATA_DIR / "photos"
FAISS_INDEX_PATH = DATA_DIR / "faiss_index.bin"
STUDENT_MAP_PATH = DATA_DIR / "student_map.json"
MODELS_DIR = PROJECT_ROOT / "models"

# ONNX Runtime intra-op thread count. Residency and lifetime of the models
# themselves are handled by app.core.model_registry, not by module globals here
# (the old _detector/_recognizer/_model_lock singletons pinned both sessions for
# the life of the process).
#
# Sized against the container's CPU allowance rather than hardcoded: with
# uvicorn --workers 4, the previous fixed value of 4 meant up to 16 compute
# threads on a 2-CPU container, which oversubscribes the scheduler and makes
# inference slower, not faster.
_ORT_INTRA_OP_THREADS = max(1, (os.cpu_count() or 2) // 2)

# Thread lock for all FAISS index write operations
_faiss_lock = threading.Lock()

# Expected student ID pattern (warn but don't reject mismatches)
_STUDENT_ID_RE = re.compile(r"^\d{3}[A-Z]{2}\d{5}$")

# Roman numeral mapping for sheet name parsing
_ROMAN_MAP = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}


def _decode_uploaded_image(photo_bytes: bytes) -> np.ndarray | None:
    """Decode uploaded bytes into BGR image, honoring EXIF orientation when available."""
    # Prefer Pillow path so mobile portrait captures are correctly rotated.
    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(photo_bytes)) as pil_img:
            processed_img = ImageOps.exif_transpose(pil_img).convert("RGB")
            rgb = np.array(processed_img)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        pass

    img_array = np.frombuffer(photo_bytes, dtype=np.uint8)
    return cv2.imdecode(img_array, cv2.IMREAD_COLOR)


def _get_faiss_master_key_bytes() -> bytes | None:
    key_hex = os.getenv("FAISS_MASTER_KEY", "")
    if not key_hex:
        return None
    try:
        key = bytes.fromhex(key_hex)
    except ValueError as exc:
        logger.error("Invalid FAISS_MASTER_KEY hex: %s", exc)
        return None
    if len(key) != 32:
        logger.error(
            "Invalid FAISS_MASTER_KEY length: expected 32 bytes, got %d", len(key)
        )
        return None
    return key


def _encrypt_faiss_artifacts_if_configured() -> None:
    """
    Encrypt FAISS artifacts when FAISS_MASTER_KEY is configured.

    Deletes plaintext artifacts after encryption to prevent data leaks.
    """
    key = _get_faiss_master_key_bytes()
    if key is None:
        return

    if FAISS_INDEX_PATH.exists():
        encrypt_file(
            str(FAISS_INDEX_PATH), str(FAISS_INDEX_PATH.with_suffix(".enc")), key
        )
        FAISS_INDEX_PATH.unlink(missing_ok=True)
    if STUDENT_MAP_PATH.exists():
        encrypt_file(
            str(STUDENT_MAP_PATH), str(STUDENT_MAP_PATH.with_suffix(".enc")), key
        )
        STUDENT_MAP_PATH.unlink(missing_ok=True)

    logger.info("Encrypted FAISS artifacts generated (.enc) and plaintext deleted.")


# ═════════════════════════════════════════════════════════════════════════════
#  ML Model Loading (lazy singleton)
# ═════════════════════════════════════════════════════════════════════════════


#: Registry key for the enrollment detector + recognizer pair.
ENROLLMENT_MODELS = "enrollment.face"


def _load_enrollment_models():
    """Build the (detector, recognizer) pair. Called by the registry on demand."""
    from src.vision.detector import SCRFDDetector
    from src.recognition.recognizer import InsightFaceRecognizer

    # intra_op_num_threads is deliberately below the old value of 4. uvicorn runs
    # 4 worker processes, so 4 intra-op threads each meant up to 16 compute
    # threads competing for the container's 2 CPUs — oversubscription that slows
    # inference down rather than speeding it up.
    ort_cfg = {
        "providers": ["CPUExecutionProvider"],
        "session_options": {
            "intra_op_num_threads": _ORT_INTRA_OP_THREADS,
            "inter_op_num_threads": 1,
            "graph_optimization_level": "ORT_ENABLE_ALL",
            "enable_mem_pattern": True,
            "enable_cpu_mem_arena": True,
        },
    }
    detector = SCRFDDetector(str(MODELS_DIR / "det_500m.onnx"), ort_cfg)
    rec_model = MODELS_DIR / "w600k_r50.onnx"
    if not rec_model.exists():
        rec_model = MODELS_DIR / "w600k_mbf.onnx"
    recognizer = InsightFaceRecognizer(str(rec_model), ort_cfg)
    logger.info(
        "ML models loaded for enrollment pipeline (recognizer: %s).", rec_model.name
    )
    return detector, recognizer


registry.register(
    ENROLLMENT_MODELS,
    _load_enrollment_models,
    idle_ttl=settings.MODEL_IDLE_TTL_SECONDS,
)


def _get_models():
    """Return the (detector, recognizer) pair, loading it if not resident.

    Blocking and CPU-bound on a cold load. Async callers must go through
    `asyncio.to_thread`; see the call sites in `process_face_enrollment*`.
    """
    return registry.get(ENROLLMENT_MODELS)


def preload_models() -> None:
    """Warm the enrollment models ahead of the first request.

    Opt-in via settings.PRELOAD_ENROLLMENT_MODELS — see the note in the app
    lifespan. The models are evicted again after
    settings.MODEL_IDLE_TTL_SECONDS of inactivity regardless of how they were
    first loaded, so preloading only affects who pays for the *first* load.
    """
    _get_models()
    logger.info("Enrollment ML models preloaded at startup.")


# ═════════════════════════════════════════════════════════════════════════════
#  XLSX Parser — AIML Attendance Report format
# ═════════════════════════════════════════════════════════════════════════════


def _parse_sheet_name(sheet_name: str) -> tuple[int | None, str | None, str | None]:
    """
    Parse sheet name like 'II AIML-A' into (year, department, section).

    Supports patterns:
      'II AIML-A', 'III CS-B', 'IV IOT-C', 'II CSBS-A', 'III DS-D'

    Returns (year, department, section) — any may be None on parse failure.
    """
    sheet_name = sheet_name.strip()
    # Pattern: <roman> <dept>-<section>
    m = re.match(r"^([IVX]+)\s+(\w+)-([A-Za-z])$", sheet_name)
    if not m:
        # Try without hyphen: "II AIML A"
        m = re.match(r"^([IVX]+)\s+(\w+)\s+([A-Za-z])$", sheet_name)
    if not m:
        return None, None, None

    roman_str = m.group(1).upper()
    department = m.group(2).upper()
    section = m.group(3).upper()

    year = _ROMAN_MAP.get(roman_str)
    return year, department, section


def parse_student_xlsx(file_bytes: bytes) -> tuple[list[StudentImport], list[str]]:
    """
    Parse an AIML Attendance Report XLSX workbook into student records.

    Each sheet represents a section (e.g. 'II AIML-A'). The parser extracts
    year/department/section from the sheet name, locates the header row
    containing REGD.NO, and reads student rows below it.

    Args:
        file_bytes: Raw bytes of the uploaded XLSX file.

    Returns:
        Tuple of (list of StudentImport records, list of warning messages).
    """
    warnings: list[str] = []
    students_by_id: dict[str, StudentImport] = {}

    wb = load_workbook(filename=io.BytesIO(file_bytes), read_only=True, data_only=True)

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        year, department, section = _parse_sheet_name(sheet_name)

        if year is None:
            # Try extracting department from header rows if sheet name fails
            warnings.append(
                f"Sheet '{sheet_name}': could not parse year/dept/section from name, skipping."
            )
            continue

        # Find the header row containing REGD.NO or REG
        header_row_idx = None
        regd_col = None
        name_col = None

        for row_idx, row in enumerate(
            ws.iter_rows(max_row=20, values_only=False), start=1
        ):
            for cell in row:
                val = str(cell.value).strip().upper() if cell.value else ""
                if (
                    "REGD" in val
                    or val == "REG"
                    or "REG.NO" in val
                    or "REGISTRATION" in val
                ):
                    header_row_idx = row_idx
                    regd_col = cell.column - 1  # 0-based
                    break
            if header_row_idx:
                break

        if header_row_idx is None or regd_col is None:
            warnings.append(f"Sheet '{sheet_name}': no REGD.NO header found, skipping.")
            continue

        # Find NAME column in the same header row
        header_cells = next(
            iter(
                ws.iter_rows(
                    min_row=header_row_idx, max_row=header_row_idx, values_only=False
                )
            )
        )
        for cell in header_cells:
            val = str(cell.value).strip().upper() if cell.value else ""
            if val == "NAME" or ("STUDENT" in val and "NAME" in val):
                name_col = cell.column - 1
                break

        if name_col is None:
            # Heuristic: NAME column is usually right after REGD.NO
            name_col = regd_col + 1
            warnings.append(
                f"Sheet '{sheet_name}': NAME column not found, using column {name_col + 1}."
            )

        # Read data rows
        sheet_count = 0
        for row in ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
            if len(row) <= max(regd_col, name_col):
                continue

            raw_id = row[regd_col]
            raw_name = row[name_col]

            if raw_id is None or raw_name is None:
                continue

            student_id = str(raw_id).strip()
            student_name = str(raw_name).strip()

            if not student_id or not student_name:
                continue

            # Skip rows that are clearly not student data (e.g. totals, blanks)
            if not re.match(r"^[A-Za-z0-9]+$", student_id):
                continue

            # Warn if ID doesn't match expected format, but still import
            if not _STUDENT_ID_RE.match(student_id):
                warnings.append(
                    f"Sheet '{sheet_name}': ID '{student_id}' doesn't match expected format (\\d{{3}}[A-Z]{{2}}\\d{{5}})."
                )

            students_by_id[student_id] = StudentImport(
                id=student_id,
                name=student_name,
                department=department,
                year=year,
                section=section,
            )
            sheet_count += 1

        if sheet_count > 0:
            logger.info(
                "Sheet '%s': parsed %d students (year=%s, dept=%s, sec=%s)",
                sheet_name,
                sheet_count,
                year,
                department,
                section,
            )
        else:
            warnings.append(f"Sheet '{sheet_name}': no student rows found.")

    wb.close()
    students = list(students_by_id.values())
    logger.info(
        "XLSX import complete: %d unique students from %d sheets.",
        len(students),
        len(wb.sheetnames),
    )
    return students, warnings


# ═════════════════════════════════════════════════════════════════════════════
#  CSV Parser — generic format
# ═════════════════════════════════════════════════════════════════════════════

# Column name mappings (lowercase key → standard field)
_ID_ALIASES = {
    "id",
    "reg_no",
    "regd_no",
    "regd.no",
    "registration_number",
    "regno",
    "regdno",
}
_NAME_ALIASES = {"name", "student_name", "full_name", "studentname"}
_DEPT_ALIASES = {"department", "dept"}
_YEAR_ALIASES = {"year"}
_SECTION_ALIASES = {"section", "sec"}


def _find_column(columns: list[str], aliases: set[str]) -> str | None:
    """Find the first column name matching any alias (case-insensitive, stripped)."""
    col_lower = {c.strip().lower().replace(" ", "_"): c for c in columns}
    for alias in aliases:
        if alias in col_lower:
            return col_lower[alias]
    return None


def parse_student_csv(file_bytes: bytes) -> tuple[list[StudentImport], list[str]]:
    """
    Parse a generic CSV file into student records.

    Supports flexible column naming (e.g. 'REGD.NO' or 'id' for student ID).
    Required columns: id, name. Optional: department, year, section.

    Args:
        file_bytes: Raw bytes of the uploaded CSV file.

    Returns:
        Tuple of (list of StudentImport records, list of warning messages).
    """
    warnings: list[str] = []

    try:
        df = pd.read_csv(io.BytesIO(file_bytes), dtype=str, keep_default_na=False)
    except Exception as e:
        return [], [f"Failed to parse CSV: {e}"]

    if df.empty:
        return [], ["CSV file is empty."]

    # Map columns
    id_col = _find_column(df.columns.tolist(), _ID_ALIASES)
    name_col = _find_column(df.columns.tolist(), _NAME_ALIASES)
    dept_col = _find_column(df.columns.tolist(), _DEPT_ALIASES)
    year_col = _find_column(df.columns.tolist(), _YEAR_ALIASES)
    sec_col = _find_column(df.columns.tolist(), _SECTION_ALIASES)

    if id_col is None:
        return [], [
            "Required column 'id' (or reg_no/regd_no/registration_number) not found."
        ]
    if name_col is None:
        return [], ["Required column 'name' (or student_name/full_name) not found."]

    students: list[StudentImport] = []
    for idx, row in df.iterrows():
        student_id = str(row[id_col]).strip()
        student_name = str(row[name_col]).strip()

        if not student_id or not student_name:
            warnings.append(f"Row {idx + 2}: empty id or name, skipping.")
            continue

        dept = str(row[dept_col]).strip() if dept_col and row.get(dept_col) else None
        year = None
        if year_col and row.get(year_col):
            try:
                year = int(row[year_col])
            except (ValueError, TypeError):
                pass
        sec = str(row[sec_col]).strip() if sec_col and row.get(sec_col) else None

        if not _STUDENT_ID_RE.match(student_id):
            warnings.append(
                f"Row {idx + 2}: ID '{student_id}' doesn't match expected format."
            )

        students.append(
            StudentImport(
                id=student_id,
                name=student_name,
                department=dept if dept else None,
                year=year,
                section=sec if sec else None,
            )
        )

    logger.info("CSV import complete: %d students parsed.", len(students))
    return students, warnings


# ═════════════════════════════════════════════════════════════════════════════
#  Bulk Upsert
# ═════════════════════════════════════════════════════════════════════════════


async def bulk_upsert_students(
    db: AsyncSession,
    students: list[StudentImport],
) -> dict[str, int]:
    """
    Insert or update students in the database.

    Uses PostgreSQL INSERT ... ON CONFLICT to upsert. Existing students
    get their name/department/year/section updated.

    Args:
        db: Async database session.
        students: List of parsed student records.

    Returns:
        Dict with keys 'inserted', 'updated', 'skipped' counts.
    """
    if not students:
        return {"inserted": 0, "updated": 0, "skipped": 0}

    inserted = 0
    updated = 0
    skipped = 0

    for student in students:
        try:
            result = await db.execute(
                text(
                    """
                    INSERT INTO students (id, name, department, year, section)
                    VALUES (:id, :name, :dept, :year, :section)
                    ON CONFLICT (id) DO UPDATE SET
                        name = EXCLUDED.name,
                        department = COALESCE(EXCLUDED.department, students.department),
                        year = COALESCE(EXCLUDED.year, students.year),
                        section = COALESCE(EXCLUDED.section, students.section)
                    RETURNING (xmax = 0) AS is_insert
                """
                ),
                {
                    "id": student.id,
                    "name": student.name,
                    "dept": student.department,
                    "year": student.year,
                    "section": student.section,
                },
            )
            row = result.scalar()
            if row:  # xmax=0 means INSERT
                inserted += 1
            else:
                updated += 1
        except Exception as e:
            logger.warning("Failed to upsert student %s: %s", student.id, e)
            skipped += 1

    await db.commit()
    logger.info(
        "Bulk upsert: inserted=%d, updated=%d, skipped=%d", inserted, updated, skipped
    )
    return {"inserted": inserted, "updated": updated, "skipped": skipped}


# ═════════════════════════════════════════════════════════════════════════════
#  Face Enrollment — photo processing pipeline
# ═════════════════════════════════════════════════════════════════════════════


async def process_face_enrollment(
    db: AsyncSession,
    student_id: str,
    photo_bytes: bytes,
) -> dict:
    """
    Process a photo upload for face enrollment.

    Detects exactly one face, aligns it, extracts a 512-dim embedding,
    saves the photo, stores the embedding in the DB, and updates the FAISS index.

    Args:
        db: Async database session.
        student_id: The student's registration number.
        photo_bytes: Raw image bytes (JPEG or PNG).

    Returns:
        Dict with student_id, photo_path, embedding_dim, faiss_index_updated, faces_detected.

    Raises:
        ValueError: If zero or multiple faces detected.
        LookupError: If student_id not found in database.
    """
    from src.vision.alignment import align_face

    # Verify student exists
    result = await db.execute(
        text("SELECT id, name FROM students WHERE id = :id"),
        {"id": student_id},
    )
    student_row = result.mappings().first()
    if not student_row:
        raise LookupError(f"Student '{student_id}' not found in database.")

    student_name = student_row["name"]

    # Decode image
    image = _decode_uploaded_image(photo_bytes)
    if image is None:
        raise ValueError("Could not decode image — invalid or corrupted file.")

    # Detect faces
    # Loaded in a thread: _get_models() builds two ONNX Runtime sessions and
    # blocks for 1-5s on a cold worker. This is an async handler, so calling it
    # directly would stall the event loop for every other in-flight request.
    detector, recognizer = await asyncio.to_thread(_get_models)
    faces = detector.detect(image, conf_threshold=0.4, nms_threshold=0.4)

    if len(faces) == 0:
        raise ValueError(
            "No face detected in photo. Please upload a clear, front-facing photo."
        )
    if len(faces) > 1:
        raise ValueError(
            f"Multiple faces detected ({len(faces)}) — use a photo with exactly 1 face."
        )

    # Align and extract embedding
    best_face = faces[0]
    aligned = align_face(image, best_face)
    embedding = recognizer.get_embedding(aligned)  # 512-dim, L2-normalized

    # Save photo to disk (resize to max 640px, re-encode as JPEG)
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    max_dim = 640
    h, w = image.shape[:2]
    if max(h, w) > max_dim:
        scale = max_dim / max(h, w)
        image = cv2.resize(image, (int(w * scale), int(h * scale)))

    photo_filename = f"{student_id}.jpg"
    photo_path = PHOTOS_DIR / photo_filename
    cv2.imwrite(str(photo_path), image, [cv2.IMWRITE_JPEG_QUALITY, 90])

    relative_photo_path = f"photos/{photo_filename}"

    # Store embedding in database
    embedding_bytes = embedding.astype(np.float32).tobytes()
    await db.execute(
        text(
            """
            UPDATE students SET
                photo_path = :photo_path,
                embedding = :embedding,
                embedding_updated_at = NOW()
            WHERE id = :id
        """
        ),
        {
            "photo_path": relative_photo_path,
            "embedding": embedding_bytes,
            "id": student_id,
        },
    )
    await db.commit()

    # Update FAISS index
    faiss_updated = False
    try:
        await asyncio.to_thread(add_to_faiss, student_id, student_name, embedding)
        faiss_updated = True
    except Exception as e:
        logger.error("Failed to update FAISS index for %s: %s", student_id, e)

    # Publish Redis notification (best-effort)
    try:
        redis = await get_redis()
        await redis.publish(
            "faiss_update",
            json.dumps(
                {
                    "action": "add",
                    "student_id": student_id,
                    "student_name": student_name,
                }
            ),
        )
    except Exception as e:
        logger.debug("Redis publish failed (non-critical): %s", e)

    logger.info(
        "Face enrolled for student %s (FAISS updated: %s)", student_id, faiss_updated
    )

    return {
        "student_id": student_id,
        "photo_path": relative_photo_path,
        "embedding_dim": 512,
        "faiss_index_updated": faiss_updated,
        "faces_detected": 1,
    }


async def process_face_enrollment_multi(
    db: AsyncSession,
    student_id: str,
    photos_bytes: list[bytes],
    min_valid_faces: int = 3,
) -> dict:
    """
    Multi-image enrollment: build a centroid embedding from multiple valid photos.

    Strategy:
      - detect exactly one face per image
      - align all valid faces
      - run batch embedding extraction
      - average and re-normalize centroid (L2)
    """
    from src.vision.alignment import align_face

    if not photos_bytes:
        raise ValueError("No photos provided for enrollment.")

    result = await db.execute(
        text("SELECT id, name FROM students WHERE id = :id"),
        {"id": student_id},
    )
    student_row = result.mappings().first()
    if not student_row:
        raise LookupError(f"Student '{student_id}' not found in database.")

    student_name = student_row["name"]
    # Loaded in a thread: _get_models() builds two ONNX Runtime sessions and
    # blocks for 1-5s on a cold worker. This is an async handler, so calling it
    # directly would stall the event loop for every other in-flight request.
    detector, recognizer = await asyncio.to_thread(_get_models)

    aligned_faces: list[np.ndarray] = []
    first_valid_image: np.ndarray | None = None

    for raw in photos_bytes:
        image = _decode_uploaded_image(raw)
        if image is None:
            continue

        faces = detector.detect(image, conf_threshold=0.4, nms_threshold=0.4)
        if len(faces) != 1:
            continue

        if first_valid_image is None:
            first_valid_image = image.copy()
        aligned_faces.append(align_face(image, faces[0]))

    raw_valid_faces = len(aligned_faces)
    if raw_valid_faces == 0:
        raise ValueError("No valid single-face images found for enrollment.")

    # Fallback: if we have at least one valid aligned face but below threshold,
    # synthesize a few conservative variants to stabilize centroid enrollment.
    working_faces: list[np.ndarray] = list(aligned_faces)
    if raw_valid_faces < min_valid_faces:
        needed = min_valid_faces - raw_valid_faces
        for idx, aligned in enumerate(aligned_faces):
            remaining = needed - (len(working_faces) - raw_valid_faces)
            if remaining <= 0:
                break
            variants = generate_enrollment_fallback_variants(
                aligned,
                needed=remaining,
                random_seed=42 + idx,
            )
            working_faces.extend(variants)

    if len(working_faces) < min_valid_faces:
        raise ValueError(
            f"Need at least {min_valid_faces} valid single-face images; got {raw_valid_faces}."
        )

    embeddings = recognizer.get_embeddings_batch(working_faces)
    centroid = compute_quality_weighted_embedding(list(embeddings))

    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    photo_filename = f"{student_id}.jpg"
    photo_path = PHOTOS_DIR / photo_filename

    if first_valid_image is not None:
        max_dim = 640
        h, w = first_valid_image.shape[:2]
        if max(h, w) > max_dim:
            scale = max_dim / max(h, w)
            first_valid_image = cv2.resize(
                first_valid_image, (int(w * scale), int(h * scale))
            )
        cv2.imwrite(str(photo_path), first_valid_image, [cv2.IMWRITE_JPEG_QUALITY, 90])

    relative_photo_path = f"photos/{photo_filename}"
    embedding_bytes = centroid.tobytes()
    await db.execute(
        text(
            """
            UPDATE students SET
                photo_path = :photo_path,
                embedding = :embedding,
                embedding_updated_at = NOW()
            WHERE id = :id
            """
        ),
        {
            "photo_path": relative_photo_path,
            "embedding": embedding_bytes,
            "id": student_id,
        },
    )
    await db.commit()

    faiss_updated = False
    try:
        await asyncio.to_thread(add_to_faiss, student_id, student_name, centroid)
        faiss_updated = True
    except Exception as e:
        logger.error("Failed to update FAISS index for %s (multi): %s", student_id, e)

    try:
        redis = await get_redis()
        await redis.publish(
            "faiss_update",
            json.dumps(
                {
                    "action": "add",
                    "student_id": student_id,
                    "student_name": student_name,
                    "mode": "centroid_multi",
                }
            ),
        )
    except Exception as e:
        logger.debug("Redis publish failed (non-critical): %s", e)

    return {
        "student_id": student_id,
        "photo_path": relative_photo_path,
        "embedding_dim": 512,
        "faiss_index_updated": faiss_updated,
        "faces_detected": raw_valid_faces,
    }


# ═════════════════════════════════════════════════════════════════════════════
#  FAISS Index Operations (thread-safe)
# ═════════════════════════════════════════════════════════════════════════════


def _stable_int_id(student_id: str) -> int:
    """
    Generate a stable positive integer ID from a student_id string.
    Uses first 8 bytes of SHA-256 hash, masked to 63 bits for FAISS int64 safety.
    """
    digest = hashlib.sha256(student_id.encode("utf-8")).digest()
    int_id = struct.unpack(">Q", digest[:8])[0] & 0x7FFFFFFFFFFFFFFF
    return int_id


def _load_student_map() -> list[dict]:
    """Load student_map.json from disk."""
    if not STUDENT_MAP_PATH.exists():
        return []
    with open(STUDENT_MAP_PATH, encoding="utf-8") as f:
        return json.load(f)


def _save_student_map(smap: list[dict]) -> None:
    """Atomically write student_map.json."""
    tmp_path = STUDENT_MAP_PATH.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(smap, f, indent=2, ensure_ascii=False)
    os.replace(str(tmp_path), str(STUDENT_MAP_PATH))
    _encrypt_faiss_artifacts_if_configured()


# Annotation is quoted: an unquoted `faiss.Index` is evaluated when the def
# executes, which resolves the lazy proxy and imports faiss at module import
# time — exactly what the deferral above is avoiding.
def _save_faiss_index(index: "faiss.Index") -> None:
    """Atomically write faiss_index.bin."""
    tmp_path = str(FAISS_INDEX_PATH) + ".tmp"
    faiss.write_index(index, tmp_path)
    os.replace(tmp_path, str(FAISS_INDEX_PATH))
    _encrypt_faiss_artifacts_if_configured()


def add_to_faiss(student_id: str, student_name: str, embedding: np.ndarray) -> None:
    """
    Add a single student embedding to the FAISS index and student map.

    Uses IndexFlatIP (cosine similarity for L2-normalized vectors).
    The student is appended to the end of the flat index and the student_map
    list. If the student already exists in the map, the old entry is kept
    (the latest index position wins at search time for flat indices).

    Thread-safe: protected by _faiss_lock.

    Args:
        student_id: Student registration number.
        student_name: Student display name.
        embedding: 512-dim float32 L2-normalized vector.
    """
    with _faiss_lock:
        # Load or create index
        if FAISS_INDEX_PATH.exists():
            index = faiss.read_index(str(FAISS_INDEX_PATH))
        else:
            index = faiss.IndexFlatIP(512)

        # Load student map
        smap = _load_student_map()

        # Add embedding to flat index
        vec = embedding.astype(np.float32).reshape(1, 512)
        faiss.normalize_L2(vec)
        index.add(vec)

        # Append to student map (position = index.ntotal - 1 after add)
        smap.append(
            {
                "id": student_id,
                "name": student_name,
            }
        )

        # Atomic writes
        _save_faiss_index(index)
        _save_student_map(smap)

        logger.info(
            "FAISS: added %s at position %d (total: %d)",
            student_id,
            index.ntotal - 1,
            index.ntotal,
        )


def rebuild_faiss_index(
    embeddings: np.ndarray,
    student_ids: list[str],
    student_names: list[str],
) -> int:
    """
    Rebuild the entire FAISS index from scratch.

    Args:
        embeddings: float32 array shape (N, 512), L2-normalized.
        student_ids: List of N student ID strings.
        student_names: List of N student name strings.

    Returns:
        Number of students indexed.
    """
    assert len(embeddings) == len(student_ids) == len(student_names)

    with _faiss_lock:
        vecs = embeddings.astype(np.float32)
        faiss.normalize_L2(vecs)

        index = faiss.IndexFlatIP(512)
        index.add(vecs)

        smap = [
            {"id": sid, "name": sname}
            for sid, sname in zip(student_ids, student_names, strict=False)
        ]

        _save_faiss_index(index)
        _save_student_map(smap)
        _encrypt_faiss_artifacts_if_configured()

        logger.info("FAISS: rebuilt index with %d vectors.", index.ntotal)
        return index.ntotal
