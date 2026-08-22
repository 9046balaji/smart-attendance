"""
Phase 1 — Student Bulk Import Pipeline (v2).

Parses XLSX with extended columns (guardian info, dob, lateral entry),
uses parse_student_id() to auto-resolve department/year/section,
creates guardian records, and supports face enrollment with JSONB encoding.
"""

import asyncio
import io
import logging
from datetime import date, datetime
from pathlib import Path

from app.core.constants import BRANCH_CODES, parse_student_id
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_parents = Path(__file__).resolve().parents
PROJECT_ROOT = _parents[3] if len(_parents) > 3 else _parents[-1]
PHOTOS_DIR = PROJECT_ROOT / "data" / "photos"


def _decode_uploaded_image(image_bytes: bytes):
    """Decode uploaded bytes into BGR image, honoring EXIF orientation when possible."""
    import cv2
    import numpy as np

    # Prefer Pillow path so orientation tags from mobile captures are respected.
    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(image_bytes)) as pil_img:
            processed_img = ImageOps.exif_transpose(pil_img).convert("RGB")
            rgb = np.array(processed_img)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        pass

    img_array = np.frombuffer(image_bytes, dtype=np.uint8)
    return cv2.imdecode(img_array, cv2.IMREAD_COLOR)


# ═══════════════════════════════════════════════════════════════════════════════
#  XLSX Parser — extended student import format
# ═══════════════════════════════════════════════════════════════════════════════


def parse_student_import_xlsx(file_bytes: bytes) -> tuple[list[dict], list[dict]]:
    """Parse student import XLSX with columns:
    student_id, name, email, phone, dob, section, enrollment_date,
    is_lateral_entry, guardian_name, guardian_phone, guardian_email,
    guardian_relationship, guardian_language

    Returns: (rows, errors)
    """
    from openpyxl import load_workbook

    wb = load_workbook(filename=io.BytesIO(file_bytes), read_only=True, data_only=True)
    ws = wb.active
    if ws is None:
        return [], [{"row": 0, "student_id": None, "reason": "No active sheet"}]

    # Find header row
    header_map: dict[str, int] = {}
    header_row_idx: int | None = None
    max_row = ws.max_row or 20

    for row_idx in range(1, min(10, max_row + 1)):
        row_cells = next(
            iter(ws.iter_rows(min_row=row_idx, max_row=row_idx, values_only=True))
        )
        for col_idx, cell_val in enumerate(row_cells):
            if cell_val is None:
                continue
            normalized = (
                str(cell_val).strip().lower().replace(" ", "_").replace(".", "")
            )
            # Map common column name variants
            col_aliases = {
                "student_id": "student_id",
                "studentid": "student_id",
                "regd_no": "student_id",
                "regdno": "student_id",
                "registration_no": "student_id",
                "reg_no": "student_id",
                "name": "name",
                "student_name": "name",
                "email": "email",
                "phone": "phone",
                "mobile": "phone",
                "dob": "dob",
                "date_of_birth": "dob",
                "section": "section",
                "enrollment_date": "enrollment_date",
                "enrolment_date": "enrollment_date",
                "is_lateral_entry": "is_lateral_entry",
                "lateral_entry": "is_lateral_entry",
                "guardian_name": "guardian_name",
                "guardian_phone": "guardian_phone",
                "guardian_mobile": "guardian_phone",
                "guardian_email": "guardian_email",
                "guardian_relationship": "guardian_relationship",
                "relationship": "guardian_relationship",
                "guardian_language": "guardian_language",
            }
            for alias, canonical in sorted(
                col_aliases.items(), key=lambda x: len(x[0]), reverse=True
            ):
                if alias in normalized:
                    header_map[canonical] = col_idx
                    break

        if "student_id" in header_map and "name" in header_map:
            header_row_idx = row_idx
            break

    if header_row_idx is None:
        wb.close()
        return [], [
            {
                "row": 0,
                "student_id": None,
                "reason": "No header row with student_id and name columns found",
            }
        ]

    rows: list[dict] = []
    errors: list[dict] = []

    def _get(row_data, key):
        idx = header_map.get(key)
        if idx is None or idx >= len(row_data):
            return None
        val = row_data[idx]
        if val is None:
            return None
        return val

    def _str(val):
        if val is None:
            return None
        return str(val).strip() if str(val).strip() else None

    def _date(val):
        if val is None:
            return None
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, date):
            return val
        try:
            return datetime.strptime(str(val).strip(), "%Y-%m-%d").date()
        except ValueError:
            try:
                return datetime.strptime(str(val).strip(), "%d/%m/%Y").date()
            except ValueError:
                return None

    def _bool(val):
        if val is None:
            return False
        if isinstance(val, bool):
            return val
        s = str(val).strip().lower()
        return s in ("true", "yes", "1", "y")

    for row_num, row_data in enumerate(
        ws.iter_rows(min_row=header_row_idx + 1, values_only=True),
        start=header_row_idx + 1,
    ):
        sid = _str(_get(row_data, "student_id"))
        name = _str(_get(row_data, "name"))

        if not sid:
            continue  # skip blank rows
        if not name:
            errors.append({"row": row_num, "student_id": sid, "reason": "Missing name"})
            continue

        # Parse student ID for department/year info
        try:
            parsed = parse_student_id(sid)
        except ValueError as e:
            errors.append({"row": row_num, "student_id": sid, "reason": str(e)})
            continue

        row_dict = {
            "student_id": parsed["raw"],
            "name": name,
            "email": _str(_get(row_data, "email")),
            "phone": _str(_get(row_data, "phone")),
            "dob": _date(_get(row_data, "dob")),
            "section": _str(_get(row_data, "section")) or parsed["section_number"],
            "enrollment_date": _date(_get(row_data, "enrollment_date")) or date.today(),
            "is_lateral_entry": _bool(_get(row_data, "is_lateral_entry")),
            "branch_code": parsed["branch_code"],
            "study_year": parsed["study_year"],
            "parsed_id": parsed,
        }

        # Guardian info
        guardian_name = _str(_get(row_data, "guardian_name"))
        if guardian_name:
            row_dict["guardian"] = {
                "name": guardian_name,
                "phone": _str(_get(row_data, "guardian_phone")),
                "email": _str(_get(row_data, "guardian_email")),
                "relationship": _str(_get(row_data, "guardian_relationship"))
                or "father",
                "preferred_language": _str(_get(row_data, "guardian_language")) or "en",
            }

        rows.append(row_dict)

    wb.close()
    return rows, errors


# ═══════════════════════════════════════════════════════════════════════════════
#  Bulk upsert students + guardians
# ═══════════════════════════════════════════════════════════════════════════════


async def bulk_import_students_v2(
    db: AsyncSession, rows: list[dict]
) -> tuple[int, int, list[dict]]:
    """Insert/update students and their guardians.

    Returns: (created, updated, errors)
    """
    created = 0
    updated = 0
    errors: list[dict] = []

    for row_idx, row in enumerate(rows, start=2):
        try:
            sid = row["student_id"]
            branch_code = row["branch_code"]

            # Resolve department_id
            dept_result = await db.execute(
                text("SELECT id FROM departments WHERE code = :c"),
                {"c": branch_code},
            )
            dept_row = dept_result.first()
            department_id = dept_row[0] if dept_row else None

            # Also get legacy department name
            branch_info = BRANCH_CODES.get(branch_code, {})
            department_name = branch_info.get("name", branch_code)

            # Check if student exists
            existing = await db.execute(
                text("SELECT id FROM students WHERE id = :sid"),
                {"sid": sid},
            )
            exists = existing.first() is not None

            if exists:
                # Update
                await db.execute(
                    text(
                        """
                        UPDATE students SET
                            name = :name,
                            email = :email,
                            phone = :phone,
                            department = :dept,
                            department_id = :dept_id,
                            year = :yr,
                            section = :sec,
                            is_lateral_entry = :lateral,
                            enrollment_date = :enroll_date,
                            dob = :dob
                        WHERE id = :sid
                    """
                    ),
                    {
                        "sid": sid,
                        "name": row["name"],
                        "email": row.get("email"),
                        "phone": row.get("phone"),
                        "dept": department_name,
                        "dept_id": department_id,
                        "yr": row["study_year"],
                        "sec": row.get("section"),
                        "lateral": row.get("is_lateral_entry", False),
                        "enroll_date": row.get("enrollment_date"),
                        "dob": row.get("dob"),
                    },
                )
                updated += 1
                logger.debug("Updated student %s", sid)
            else:
                # Insert
                await db.execute(
                    text(
                        """
                        INSERT INTO students
                            (id, name, email, phone, department, department_id,
                             year, section, is_lateral_entry, enrollment_date, dob,
                             is_active, enrolled_at)
                        VALUES
                            (:sid, :name, :email, :phone, :dept, :dept_id,
                             :yr, :sec, :lateral, :enroll_date, :dob,
                             TRUE, NOW())
                    """
                    ),
                    {
                        "sid": sid,
                        "name": row["name"],
                        "email": row.get("email"),
                        "phone": row.get("phone"),
                        "dept": department_name,
                        "dept_id": department_id,
                        "yr": row["study_year"],
                        "sec": row.get("section"),
                        "lateral": row.get("is_lateral_entry", False),
                        "enroll_date": row.get("enrollment_date"),
                        "dob": row.get("dob"),
                    },
                )
                created += 1
                logger.debug("Created student %s", sid)

            # Handle guardian
            guardian = row.get("guardian")
            if guardian:
                # Validate relationship value
                valid_rels = ("father", "mother", "guardian", "spouse")
                rel = guardian.get("relationship", "father").lower()
                if rel not in valid_rels:
                    rel = "guardian"

                valid_langs = ("en", "te")
                lang = guardian.get("preferred_language", "en").lower()
                if lang not in valid_langs:
                    lang = "en"

                # Upsert guardian (match by student_id + name)
                await db.execute(
                    text(
                        """
                        INSERT INTO guardians
                            (student_id, name, relationship, phone, email,
                             whatsapp_number, preferred_language)
                        VALUES
                            (:sid, :name, :rel, :phone, :email,
                             :phone, :lang)
                        ON CONFLICT (student_id, relationship)
                        DO UPDATE SET
                            phone = COALESCE(EXCLUDED.phone, guardians.phone),
                            email = COALESCE(EXCLUDED.email, guardians.email),
                            whatsapp_number = COALESCE(EXCLUDED.whatsapp_number, guardians.whatsapp_number)
                    """
                    ),
                    {
                        "sid": sid,
                        "name": guardian["name"],
                        "rel": rel,
                        "phone": guardian.get("phone"),
                        "email": guardian.get("email"),
                        "lang": lang,
                    },
                )

        except Exception as exc:
            errors.append(
                {
                    "row": row_idx,
                    "student_id": row.get("student_id"),
                    "reason": str(exc),
                }
            )
            logger.warning(
                "Student import error for %s: %s",
                row.get("student_id"),
                exc,
                exc_info=True,
            )

    await db.commit()
    logger.info(
        "Student v2 import: %d created, %d updated, %d errors",
        created,
        updated,
        len(errors),
    )
    return created, updated, errors


# ═══════════════════════════════════════════════════════════════════════════════
#  Face enrollment (v2 — JSONB encoding)
# ═══════════════════════════════════════════════════════════════════════════════


async def face_enroll_student_v2(
    db: AsyncSession, student_id: str, image_bytes: bytes
) -> dict:
    """Process face enrollment: detect face, extract embedding, and dual-write.

    Writes both JSONB (face_encoding) and BYTEA (embedding) for compatibility.
    Returns: {success, encoding_dim, student_name, embedding, is_face_placeholder, faiss_index_updated}
    Raises: LookupError (student not found), ValueError (no face / bad image)
    """
    import json

    # Verify student exists
    result = await db.execute(
        text("SELECT id, name FROM students WHERE id = :sid"),
        {"sid": student_id},
    )
    student = result.mappings().first()
    if not student:
        raise LookupError(f"Student '{student_id}' not found")
    student_name = student["name"]

    # Save image
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    # Use a safe filename
    safe_sid = "".join(c if c.isalnum() else "_" for c in student_id)
    photo_path = PHOTOS_DIR / f"{safe_sid}.jpg"
    photo_path.write_bytes(image_bytes)
    relative_photo_path = f"photos/{safe_sid}.jpg"

    # Attempt face detection and embedding
    is_face_placeholder = False
    try:
        import numpy as np

        img = _decode_uploaded_image(image_bytes)
        if img is None:
            raise ValueError("Could not decode image")

        # Try to use the ML pipeline if available
        try:
            from app.services.enrollment.enrollment import _get_models

            detector, recognizer = _get_models()
            faces = detector.detect(img, threshold=0.5)
            if not faces:
                raise ValueError("No faces detected in the image")
            # Use the largest / most confident face
            best_face = max(faces, key=lambda f: f.get("det_score", 0))
            bbox = best_face["bbox"]
            kps = best_face.get("kps")
            embedding = recognizer.get_embedding(img, bbox, kps)
            if embedding is None:
                raise ValueError("Could not extract face embedding")
            embedding = np.asarray(embedding, dtype=np.float32).reshape(-1)
            encoding_list = embedding.tolist()
            encoding_dim = len(encoding_list)
        except ImportError:
            # ML models not available — generate a placeholder 128-dim encoding
            logger.warning(
                "ML models not available for face enrollment; storing placeholder encoding for %s",
                student_id,
            )
            is_face_placeholder = True
            encoding_list = [0.0] * 128
            encoding_dim = 128
            embedding = np.zeros((512,), dtype=np.float32)

    except (ImportError, Exception) as exc:
        # If cv2 is not available or any error, store placeholder
        logger.warning("Face encoding failed for %s: %s", student_id, exc)
        import numpy as np

        is_face_placeholder = True
        encoding_list = [0.0] * 128
        encoding_dim = 128
        embedding = np.zeros((512,), dtype=np.float32)

    # Keep embedding BYTEA shape compatible with edge/FAISS pipeline.
    if embedding.shape[0] != 512:
        if embedding.shape[0] > 512:
            embedding = embedding[:512]
        else:
            import numpy as np

            embedding = np.pad(
                embedding, (0, 512 - embedding.shape[0]), mode="constant"
            )

    # IndexFlatIP expects unit-norm vectors for cosine similarity behavior.
    norm = float(np.linalg.norm(embedding))
    if norm > 1e-6:
        embedding = embedding / norm

    embedding_bytes = embedding.astype(np.float32).tobytes()

    # Store encoding + embedding and both image paths
    await db.execute(
        text(
            """
            UPDATE students SET
                face_encoding = CAST(:enc AS jsonb),
                embedding = :emb_bytes,
                face_image_path = :path,
                photo_path = :rel_path,
                is_face_placeholder = :is_face_placeholder,
                embedding_updated_at = NOW()
            WHERE id = :sid
        """
        ),
        {
            "sid": student_id,
            "enc": json.dumps(encoding_list),
            "emb_bytes": embedding_bytes,
            "path": str(photo_path),
            "rel_path": relative_photo_path,
            "is_face_placeholder": is_face_placeholder,
        },
    )
    await db.commit()

    faiss_index_updated = False
    if not is_face_placeholder:
        try:
            from app.services.enrollment.enrollment import add_to_faiss

            await asyncio.to_thread(add_to_faiss, student_id, student_name, embedding)
            faiss_index_updated = True
        except Exception as exc:
            logger.error(
                "Failed to update FAISS index for %s in v2 flow: %s", student_id, exc
            )

    logger.info(
        "Face enrolled for student %s (dim=%d, placeholder=%s, faiss=%s)",
        student_id,
        encoding_dim,
        is_face_placeholder,
        faiss_index_updated,
    )
    return {
        "success": True,
        "encoding_dim": encoding_dim,
        "student_name": student_name,
        "embedding": embedding,
        "is_face_placeholder": is_face_placeholder,
        "faiss_index_updated": faiss_index_updated,
    }


# ═══════════════════════════════════════════════════════════════════════════════
#  Student listing with v2 filters
# ═══════════════════════════════════════════════════════════════════════════════


async def list_students_v2(
    db: AsyncSession,
    department_code: str | None = None,
    year: int | None = None,
    section: str | None = None,
    is_active: bool | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """Query students with filters. Returns (rows, total_count)."""
    conditions = []
    params: dict = {"lim": limit, "off": offset}

    if department_code:
        conditions.append(
            """
            (s.department_id IN (SELECT id FROM departments WHERE code = :dept_code)
             OR s.department ILIKE '%' || :dept_code || '%')
        """
        )
        params["dept_code"] = department_code.upper()
    if year is not None:
        conditions.append("s.year = :yr")
        params["yr"] = year
    if section is not None:
        conditions.append("s.section = :sec")
        params["sec"] = section
    if is_active is not None:
        conditions.append("s.is_active = :active")
        params["active"] = is_active
    if search:
        conditions.append("(s.id ILIKE :q OR s.name ILIKE :q)")
        params["q"] = f"%{search}%"

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    count_result = await db.execute(
        text(f"SELECT COUNT(*) FROM students s {where}"),
        params,
    )
    total = count_result.scalar() or 0

    result = await db.execute(
        text(
            f"""
            SELECT s.id, s.name, s.email, s.phone, s.department, s.year,
                   s.section, s.campus_id, s.is_lateral_entry,
                   s.enrollment_date, s.dob, s.is_active,
                   (s.face_encoding IS NOT NULL OR s.face_image_path IS NOT NULL) AS has_face_enrolled,
                   s.enrolled_at AS created_at,
                   d.code AS department_code
            FROM students s
            LEFT JOIN departments d ON d.id = s.department_id
            {where}
            ORDER BY s.name
            LIMIT :lim OFFSET :off
        """
        ),
        params,
    )
    rows = [dict(r) for r in result.mappings().all()]
    return rows, total
