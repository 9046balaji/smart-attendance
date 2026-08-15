"""
Phase 1 — Holiday Calendar Management.

CRUD endpoints for holidays + CSV/XLSX bulk import.
"""

import io
import logging
from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

VALID_HOLIDAY_TYPES = ("national", "state", "university", "exam_suspension")


async def create_holiday(
    db: AsyncSession,
    campus_id: int,
    holiday_date: date,
    name: str,
    holiday_type: str,
    cancel_sessions: bool = False,
) -> tuple[dict, list[str]]:
    """Create a single holiday record.

    Returns: (holiday_dict, warnings)
    """
    warnings: list[str] = []

    # Check if sessions exist for this date + campus
    sessions_result = await db.execute(
        text(
            """
            SELECT id, class_id, subject FROM sessions
            WHERE session_date = :hd
              AND (campus_id = :cid OR campus_id IS NULL)
        """
        ),
        {"hd": holiday_date, "cid": campus_id},
    )
    existing_sessions = sessions_result.mappings().all()

    if existing_sessions:
        if cancel_sessions:
            for sess in existing_sessions:
                await db.execute(
                    text("UPDATE sessions SET status = 'cancelled' WHERE id = :sid"),
                    {"sid": sess["id"]},
                )
            warnings.append(
                f"{len(existing_sessions)} session(s) cancelled for {holiday_date}"
            )
        else:
            warnings.append(
                f"{len(existing_sessions)} session(s) exist for {holiday_date}. "
                f"Use ?cancel_sessions=true to cancel them."
            )

    result = await db.execute(
        text(
            """
            INSERT INTO holidays (campus_id, holiday_date, name, type)
            VALUES (:cid, :hd, :name, :type)
            ON CONFLICT (campus_id, holiday_date) DO UPDATE SET
                name = EXCLUDED.name, type = EXCLUDED.type
            RETURNING id, campus_id, holiday_date, name, type, created_at
        """
        ),
        {"cid": campus_id, "hd": holiday_date, "name": name, "type": holiday_type},
    )
    row = result.mappings().first()
    await db.commit()

    return dict(row), warnings


async def import_holidays_bulk(
    db: AsyncSession, file_bytes: bytes, filename: str
) -> tuple[int, list[dict]]:
    """Bulk-import holidays from XLSX or CSV.

    Expected columns: date, name, type, campus_code

    Returns: (created_count, errors)
    """
    errors: list[dict] = []
    created = 0

    if filename.lower().endswith(".csv"):
        rows = _parse_holidays_csv(file_bytes)
    elif filename.lower().endswith(".xlsx"):
        rows = _parse_holidays_xlsx(file_bytes)
    else:
        return 0, [{"row": 0, "reason": f"Unsupported format: {filename}"}]

    for row_num, row in enumerate(rows, start=2):
        try:
            # Resolve campus
            campus_code = row.get("campus_code", "GNT")
            campus_result = await db.execute(
                text("SELECT id FROM campuses WHERE code = :c"),
                {"c": campus_code.upper()},
            )
            campus_row = campus_result.first()
            if not campus_row:
                errors.append(
                    {
                        "row": row_num,
                        "reason": f"Campus code '{campus_code}' not found",
                    }
                )
                continue
            campus_id = campus_row[0]

            holiday_type = row.get("type", "university").lower()
            if holiday_type not in VALID_HOLIDAY_TYPES:
                holiday_type = "university"

            holiday_date = row.get("date")
            if isinstance(holiday_date, str):
                try:
                    holiday_date = datetime.strptime(holiday_date, "%Y-%m-%d").date()
                except ValueError:
                    try:
                        holiday_date = datetime.strptime(
                            holiday_date, "%d/%m/%Y"
                        ).date()
                    except ValueError:
                        errors.append(
                            {
                                "row": row_num,
                                "reason": f"Invalid date format: {row.get('date')}",
                            }
                        )
                        continue
            elif isinstance(holiday_date, datetime):
                holiday_date = holiday_date.date()
            elif not isinstance(holiday_date, date):
                errors.append(
                    {
                        "row": row_num,
                        "reason": "Missing or invalid date",
                    }
                )
                continue

            name = row.get("name", "").strip()
            if not name:
                errors.append({"row": row_num, "reason": "Missing holiday name"})
                continue

            await db.execute(
                text(
                    """
                    INSERT INTO holidays (campus_id, holiday_date, name, type)
                    VALUES (:cid, :hd, :name, :type)
                    ON CONFLICT (campus_id, holiday_date) DO UPDATE SET
                        name = EXCLUDED.name, type = EXCLUDED.type
                """
                ),
                {
                    "cid": campus_id,
                    "hd": holiday_date,
                    "name": name,
                    "type": holiday_type,
                },
            )
            created += 1

        except Exception as exc:
            errors.append({"row": row_num, "reason": str(exc)})
            logger.warning("Holiday import error at row %d: %s", row_num, exc)

    await db.commit()
    logger.info("Holiday import: %d created, %d errors", created, len(errors))
    return created, errors


def _parse_holidays_csv(file_bytes: bytes) -> list[dict]:
    """Parse CSV holiday data."""
    import csv

    text_io = io.StringIO(file_bytes.decode("utf-8-sig"))
    reader = csv.DictReader(text_io)
    rows = []
    for row in reader:
        # Normalize keys
        normalized = {}
        for k, v in row.items():
            key = k.strip().lower().replace(" ", "_")
            normalized[key] = v
        rows.append(normalized)
    return rows


def _parse_holidays_xlsx(file_bytes: bytes) -> list[dict]:
    """Parse XLSX holiday data."""
    from openpyxl import load_workbook

    wb = load_workbook(filename=io.BytesIO(file_bytes), read_only=True, data_only=True)
    ws = wb.active
    if ws is None:
        return []

    headers: list[str] = []
    rows: list[dict] = []

    for row_idx, row_data in enumerate(ws.iter_rows(values_only=True), start=1):
        if row_idx == 1:
            headers = [
                str(c).strip().lower().replace(" ", "_") if c else f"col_{i}"
                for i, c in enumerate(row_data)
            ]
            continue

        row_dict = {}
        for i, val in enumerate(row_data):
            if i < len(headers):
                row_dict[headers[i]] = val
        if any(v for v in row_dict.values()):
            rows.append(row_dict)

    wb.close()
    return rows


async def list_holidays(
    db: AsyncSession,
    campus_id: int | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[dict]:
    """Query holidays with optional filters."""
    conditions = []
    params: dict = {}

    if campus_id is not None:
        conditions.append("campus_id = :cid")
        params["cid"] = campus_id
    if from_date:
        conditions.append("holiday_date >= :fd")
        params["fd"] = from_date
    if to_date:
        conditions.append("holiday_date <= :td")
        params["td"] = to_date

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    result = await db.execute(
        text(
            f"""
            SELECT id, campus_id, holiday_date, name, type, created_at
            FROM holidays
            {where}
            ORDER BY holiday_date
        """
        ),
        params,
    )
    return [dict(r) for r in result.mappings().all()]


async def delete_holiday(db: AsyncSession, holiday_id: int) -> bool:
    """Delete a holiday by ID. Returns True if deleted, False if not found."""
    result = await db.execute(
        text("DELETE FROM holidays WHERE id = :hid RETURNING id"),
        {"hid": holiday_id},
    )
    deleted = result.first() is not None
    if deleted:
        await db.commit()
    return deleted


def is_exam_period(target_date: date, exam_ranges: list[tuple[date, date]] | None = None) -> bool:
    """
    Check if a target date falls within an official university examination window.
    """
    if not exam_ranges:
        return False
    for start_dt, end_dt in exam_ranges:
        if start_dt <= target_date <= end_dt:
            return True
    return False

