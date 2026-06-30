"""
Phase 1 — Timetable v2 XLSX Import & Auto-Session Generation.

Parses pipe-delimited XLSX timetables (SUBJECT_CODE | FACULTY | ROOM | TYPE),
resolves/creates subjects, fuzzy-matches faculty, creates timetable_slot records,
and generates sessions for date ranges (skipping Sundays & holidays).
"""

import logging
import re
from datetime import date, timedelta
from difflib import get_close_matches
from io import BytesIO

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import DAY_MAP_V2, DAY_NAMES_V2, PERIOD_TIMES, python_weekday_to_dow

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
#  XLSX Parser — pipe-delimited cells
# ═══════════════════════════════════════════════════════════════════════════════


def _parse_pipe_cell(raw: str | None) -> dict | None:
    """Parse a timetable cell: 'SUBJECT_CODE | FACULTY_NAME | ROOM | TYPE'.

    TYPE is optional, defaults to 'L'. Returns None for empty/break cells.
    """
    if not raw or not raw.strip():
        return None

    raw = raw.strip()
    if raw.upper() in ("BREAK", "LUNCH", "FREE", "-", ""):
        return None

    parts = [p.strip() for p in raw.split("|")]
    if not parts or not parts[0]:
        return None

    subject_code = parts[0].upper()
    faculty_name = parts[1] if len(parts) > 1 and parts[1] else None
    room = parts[2] if len(parts) > 2 and parts[2] else None
    session_type = parts[3].upper() if len(parts) > 3 and parts[3] else "L"

    if session_type not in ("L", "T", "P"):
        session_type = "L"

    return {
        "subject_code": subject_code,
        "faculty_name": faculty_name,
        "room": room,
        "session_type": session_type,
    }


def parse_timetable_xlsx_v2(
    file_bytes: bytes,
    department_code: str,
    year: int,
    section: str,
    effective_from: date,
) -> tuple[list[dict], list[str], list[str]]:
    """Parse a timetable XLSX with pipe-delimited cells.

    Expected layout:
      - Rows = periods (1-8)
      - Columns = days (Mon-Sat)
      - Each cell: 'SUBJECT_CODE | FACULTY | ROOM | TYPE'

    Returns: (parsed_slots, warnings, errors)
    """
    from openpyxl import load_workbook

    wb = load_workbook(filename=BytesIO(file_bytes), data_only=True, read_only=False)
    ws = wb.active
    if ws is None:
        return [], ["No active sheet found"], []

    warnings: list[str] = []
    errors: list[str] = []
    slots: list[dict] = []

    # Try to locate the header row with day names
    header_row: int | None = None
    day_col_map: dict[int, int] = {}  # column_index -> day_of_week (1-6)

    for r in range(1, min(10, ws.max_row + 1)):
        row_days = {}
        for c in range(1, ws.max_column + 1):
            val = str(ws.cell(row=r, column=c).value or "").strip().upper()
            for day_key, dow in DAY_MAP_V2.items():
                if val.startswith(day_key[:3]):
                    row_days[c] = dow
                    break
        if len(row_days) >= 3:  # At least 3 day columns found
            header_row = r
            day_col_map = row_days
            break

    if header_row is None:
        # Fallback: assume first row is header, columns 2-7 are Mon-Sat
        warnings.append("Could not find day headers; assuming columns 2-7 = Mon-Sat")
        header_row = 1
        for idx, dow in enumerate(range(1, 7), start=2):
            day_col_map[idx] = dow

    # Parse data rows: each row is a period
    period_num = 0
    for r in range(header_row + 1, ws.max_row + 1):
        # Try to detect period number from first column
        first_col = str(ws.cell(row=r, column=1).value or "").strip()
        if not first_col:
            continue

        # Check if it's a period number
        period_match = re.match(r"^(\d)$", first_col)
        if period_match:
            period_num = int(period_match.group(1))
        else:
            # Try roman numeral
            roman_map = {
                "I": 1,
                "II": 2,
                "III": 3,
                "IV": 4,
                "V": 5,
                "VI": 6,
                "VII": 7,
                "VIII": 8,
            }
            roman_match = re.match(r"^(VIII|VII|VI|V|IV|III|II|I)$", first_col.upper())
            if roman_match:
                period_num = roman_map.get(roman_match.group(1), 0)
            else:
                # Could be a label like "P1", "Period 1"
                p_match = re.search(r"(\d)", first_col)
                if p_match:
                    period_num = int(p_match.group(1))
                else:
                    continue

        if period_num < 1 or period_num > 8:
            continue

        times = PERIOD_TIMES.get(period_num)
        if not times:
            continue

        for col, dow in day_col_map.items():
            raw_val = str(ws.cell(row=r, column=col).value or "").strip()
            parsed = _parse_pipe_cell(raw_val)
            if parsed is None:
                continue

            slots.append(
                {
                    "department_code": department_code.upper(),
                    "year": year,
                    "section": section.upper(),
                    "day_of_week": dow,
                    "period_number": period_num,
                    "start_time": times[0],
                    "end_time": times[1],
                    "session_type": parsed["session_type"],
                    "effective_from": effective_from,
                    **parsed,
                }
            )

    wb.close()

    if not slots:
        warnings.append("No valid timetable slots parsed from the worksheet")

    return slots, warnings, errors


# ═══════════════════════════════════════════════════════════════════════════════
#  Faculty fuzzy-match helper
# ═══════════════════════════════════════════════════════════════════════════════


async def _resolve_faculty(
    db: AsyncSession, faculty_name: str
) -> tuple[str | None, str | None]:
    """Fuzzy-match faculty name against users table.

    Returns (user_id, matched_name) or (None, None).
    """
    if not faculty_name:
        return None, None

    # Exact match first
    result = await db.execute(
        text(
            """
            SELECT id, full_name FROM users
            WHERE role IN ('faculty', 'admin', 'superadmin')
              AND is_active = TRUE
              AND LOWER(full_name) = LOWER(:name)
            LIMIT 1
        """
        ),
        {"name": faculty_name},
    )
    row = result.mappings().first()
    if row:
        return str(row["id"]), row["full_name"]

    # Fuzzy match
    all_result = await db.execute(
        text(
            """
            SELECT id, full_name FROM users
            WHERE role IN ('faculty', 'admin', 'superadmin')
              AND is_active = TRUE
        """
        )
    )
    all_faculty = {r["full_name"]: str(r["id"]) for r in all_result.mappings().all()}
    if not all_faculty:
        return None, None

    matches = get_close_matches(faculty_name, all_faculty.keys(), n=1, cutoff=0.6)
    if matches:
        matched = matches[0]
        return all_faculty[matched], matched

    return None, None


# ═══════════════════════════════════════════════════════════════════════════════
#  Resolve / upsert helpers
# ═══════════════════════════════════════════════════════════════════════════════


async def _resolve_or_create_subject(
    db: AsyncSession, code: str, department_id: int | None = None
) -> int:
    """Get subject ID by code, creating it if it doesn't exist."""
    result = await db.execute(
        text("SELECT id FROM subjects WHERE code = :code"),
        {"code": code},
    )
    row = result.first()
    if row:
        return row[0]

    # Create new subject with code as name placeholder
    result = await db.execute(
        text(
            """
            INSERT INTO subjects (code, name, department_id)
            VALUES (:code, :name, :dept_id)
            RETURNING id
        """
        ),
        {"code": code, "name": code, "dept_id": department_id},
    )
    return result.scalar_one()


async def _resolve_room(db: AsyncSession, room_number: str) -> int | None:
    """Get room ID by room_number, or return None."""
    if not room_number:
        return None
    result = await db.execute(
        text("SELECT id FROM rooms WHERE room_number = :rn LIMIT 1"),
        {"rn": room_number},
    )
    row = result.first()
    return row[0] if row else None


async def _get_department_id(db: AsyncSession, code: str) -> int | None:
    """Get department ID by code."""
    result = await db.execute(
        text("SELECT id FROM departments WHERE code = :c"),
        {"c": code.upper()},
    )
    row = result.first()
    return row[0] if row else None


# ═══════════════════════════════════════════════════════════════════════════════
#  Store timetable slots
# ═══════════════════════════════════════════════════════════════════════════════


async def store_timetable_slots_v2(
    db: AsyncSession,
    slots: list[dict],
    force: bool = False,
) -> tuple[int, list[str], list[str]]:
    """Insert timetable_slot records from parsed XLSX data.

    Returns: (slots_created, warnings, errors)
    """
    created = 0
    warnings: list[str] = []
    errors: list[str] = []

    for slot in slots:
        try:
            dept_code = slot["department_code"]
            dept_id = await _get_department_id(db, dept_code)

            subject_id = await _resolve_or_create_subject(
                db, slot["subject_code"], dept_id
            )

            faculty_id, matched_faculty = await _resolve_faculty(
                db, slot.get("faculty_name")
            )
            if slot.get("faculty_name") and not faculty_id:
                warnings.append(
                    f"Faculty '{slot['faculty_name']}' not found "
                    f"(period {slot['period_number']}, day {slot['day_of_week']})"
                )

            room_id_fk = await _resolve_room(db, slot.get("room"))
            if slot.get("room") and not room_id_fk:
                warnings.append(
                    f"Room '{slot['room']}' not found "
                    f"(period {slot['period_number']}, day {slot['day_of_week']})"
                )

            # Check for duplicate
            dup = await db.execute(
                text(
                    """
                    SELECT id FROM timetable_slots
                    WHERE department = :dept AND year = :yr AND section = :sec
                      AND day_of_week = :dow AND period = :period
                      AND effective_from = :eff
                      AND effective_to IS NULL
                """
                ),
                {
                    "dept": dept_code,
                    "yr": slot["year"],
                    "sec": slot["section"],
                    "dow": slot["day_of_week"],
                    "period": slot["period_number"],
                    "eff": slot["effective_from"],
                },
            )
            existing = dup.first()

            if existing and not force:
                warnings.append(
                    f"Duplicate slot: {dept_code} Y{slot['year']}-{slot['section']} "
                    f"day={slot['day_of_week']} period={slot['period_number']} — "
                    f"use ?force=true to overwrite"
                )
                continue

            if existing and force:
                # Update existing
                await db.execute(
                    text(
                        """
                        UPDATE timetable_slots SET
                            subject_code = :subj_code,
                            subject_name = :subj_code,
                            subject_id = :subj_id,
                            faculty_name = :faculty_name,
                            faculty_id = :faculty_id,
                            room_id = :room,
                            room_id_fk = :room_fk,
                            session_type = :stype,
                            department_id = :dept_id,
                            start_time = :st::time,
                            end_time = :et::time
                        WHERE id = :id
                    """
                    ),
                    {
                        "subj_code": slot["subject_code"],
                        "subj_id": subject_id,
                        "faculty_name": matched_faculty or slot.get("faculty_name"),
                        "faculty_id": faculty_id,
                        "room": slot.get("room"),
                        "room_fk": room_id_fk,
                        "stype": slot["session_type"],
                        "dept_id": dept_id,
                        "st": slot["start_time"],
                        "et": slot["end_time"],
                        "id": existing[0],
                    },
                )
                created += 1
            else:
                # Insert new
                await db.execute(
                    text(
                        """
                        INSERT INTO timetable_slots
                            (department, year, section, day_of_week, period,
                             start_time, end_time, subject_code, subject_name,
                             room_id, faculty_name, is_lab, effective_from,
                             department_id, subject_id, faculty_id, room_id_fk,
                             session_type, campus_id)
                        VALUES
                            (:dept, :yr, :sec, :dow, :period,
                             :st::time, :et::time, :subj_code, :subj_code,
                             :room, :faculty_name, :is_lab, :eff,
                             :dept_id, :subj_id, :faculty_id, :room_fk,
                             :stype, NULL)
                    """
                    ),
                    {
                        "dept": dept_code,
                        "yr": slot["year"],
                        "sec": slot["section"],
                        "dow": slot["day_of_week"],
                        "period": slot["period_number"],
                        "st": slot["start_time"],
                        "et": slot["end_time"],
                        "subj_code": slot["subject_code"],
                        "room": slot.get("room"),
                        "faculty_name": matched_faculty or slot.get("faculty_name"),
                        "is_lab": slot["session_type"] == "P",
                        "eff": slot["effective_from"],
                        "dept_id": dept_id,
                        "subj_id": subject_id,
                        "faculty_id": faculty_id,
                        "room_fk": room_id_fk,
                        "stype": slot["session_type"],
                    },
                )
                created += 1

        except Exception as exc:
            errors.append(
                f"Error processing slot period={slot.get('period_number')} "
                f"day={slot.get('day_of_week')}: {exc}"
            )
            logger.warning("Slot insert error: %s", exc, exc_info=True)

    await db.commit()
    logger.info(
        "Timetable v2 import: %d created, %d warnings, %d errors",
        created,
        len(warnings),
        len(errors),
    )
    return created, warnings, errors


# ═══════════════════════════════════════════════════════════════════════════════
#  Session Generation
# ═══════════════════════════════════════════════════════════════════════════════


async def generate_sessions_for_range(
    db: AsyncSession,
    from_date: date,
    to_date: date,
    department_code: str | None = None,
    campus_id: int | None = None,
) -> tuple[int, list[str], int]:
    """Create session records from timetable_slots for a date range.

    Skips Sundays and holidays. Returns (sessions_created, days_skipped, days_processed).
    """
    sessions_created = 0
    days_skipped_holiday: list[str] = []
    days_processed = 0

    # Preload holidays for the date range
    holiday_params: dict = {"from_d": from_date, "to_d": to_date}
    holiday_conditions = ["holiday_date >= :from_d AND holiday_date <= :to_d"]
    if campus_id:
        holiday_conditions.append("campus_id = :cid")
        holiday_params["cid"] = campus_id

    holidays_result = await db.execute(
        text(
            f"""
            SELECT holiday_date, name FROM holidays
            WHERE {" AND ".join(holiday_conditions)}
        """
        ),
        holiday_params,
    )
    holidays_by_date: dict[date, str] = {
        row["holiday_date"]: row["name"] for row in holidays_result.mappings().all()
    }

    current = from_date
    while current <= to_date:
        # Skip Sundays (weekday 6)
        if current.weekday() == 6:
            current += timedelta(days=1)
            continue

        # Skip holidays
        if current in holidays_by_date:
            days_skipped_holiday.append(
                f"{current.isoformat()} ({holidays_by_date[current]})"
            )
            current += timedelta(days=1)
            continue

        days_processed += 1

        # Map Python weekday (0=Mon) to schema day_of_week (1=Mon..6=Sat)
        dow = python_weekday_to_dow(current.weekday())

        # Find timetable slots for this day
        slot_conditions = [
            "ts.day_of_week = :dow",
            "ts.effective_from <= :cdate",
            "(ts.effective_to IS NULL OR ts.effective_to >= :cdate)",
        ]
        slot_params: dict = {"dow": dow, "cdate": current}

        if department_code:
            slot_conditions.append("ts.department = :dept")
            slot_params["dept"] = department_code.upper()
        if campus_id:
            slot_conditions.append("ts.campus_id = :cid")
            slot_params["cid"] = campus_id

        slots_result = await db.execute(
            text(
                f"""
                SELECT ts.id, ts.subject_code, ts.subject_name, ts.room_id,
                       ts.start_time, ts.end_time, ts.department, ts.year,
                       ts.section, ts.faculty_name, ts.subject_id,
                       ts.faculty_id, ts.room_id_fk, ts.department_id,
                       ts.session_type, ts.campus_id
                FROM timetable_slots ts
                WHERE {" AND ".join(slot_conditions)}
            """
            ),
            slot_params,
        )
        slots = slots_result.mappings().all()

        for slot in slots:
            # Check if session already exists for this slot+date
            existing = await db.execute(
                text(
                    """
                    SELECT id FROM sessions
                    WHERE timetable_slot_id = :tsid AND session_date = :sd
                """
                ),
                {"tsid": slot["id"], "sd": current},
            )
            if existing.first():
                continue

            # Build class_id for backward compatibility
            class_id = f"{slot['department']}-{slot['year']}{slot['section']}"

            start_dt = None
            if slot["start_time"]:
                from datetime import datetime

                from app.core.constants import IST

                start_dt = datetime.combine(current, slot["start_time"], tzinfo=IST)

            session_type_val = slot.get("session_type") or "L"

            await db.execute(
                text(
                    """
                    INSERT INTO sessions
                        (room_id, class_id, subject, started_at, ended_at,
                         timetable_slot_id, subject_id, faculty_id, room_id_fk,
                         department_id, year, section, session_date,
                         start_time, end_time, session_type, campus_id,
                         status)
                    VALUES
                        (:room_id, :class_id, :subject, :started_at, :ended_at,
                         :ts_id, :subj_id, :fac_id, :room_fk,
                         :dept_id, :yr, :sec, :sd,
                         :st, :et, :stype, :camp_id,
                         'scheduled')
                """
                ),
                {
                    "room_id": slot["room_id"] or "TBD",
                    "class_id": class_id,
                    "subject": slot["subject_name"],
                    "started_at": start_dt,
                    "ended_at": None,
                    "ts_id": slot["id"],
                    "subj_id": slot.get("subject_id"),
                    "fac_id": slot.get("faculty_id"),
                    "room_fk": slot.get("room_id_fk"),
                    "dept_id": slot.get("department_id"),
                    "yr": slot["year"],
                    "sec": slot["section"],
                    "sd": current,
                    "st": slot["start_time"],
                    "et": slot["end_time"],
                    "stype": session_type_val,
                    "camp_id": slot.get("campus_id"),
                },
            )
            sessions_created += 1

        current += timedelta(days=1)

    await db.commit()
    logger.info(
        "Session generation: %d created, %d days processed, %d holidays skipped",
        sessions_created,
        days_processed,
        len(days_skipped_holiday),
    )
    return sessions_created, days_skipped_holiday, days_processed


# ═══════════════════════════════════════════════════════════════════════════════
#  Timetable grid query
# ═══════════════════════════════════════════════════════════════════════════════


async def get_timetable_week(
    db: AsyncSession,
    department_code: str,
    year: int,
    section: str,
    week_start: date,
) -> dict:
    """Get timetable grid for a section for the given week, including holidays."""
    week_end = week_start + timedelta(days=5)  # Mon-Sat

    # Get timetable slots
    result = await db.execute(
        text(
            """
            SELECT ts.id, ts.day_of_week, ts.period AS period_number,
                   ts.start_time, ts.end_time,
                   ts.subject_code, ts.subject_name,
                   ts.faculty_name, ts.room_id,
                   ts.session_type
            FROM timetable_slots ts
            WHERE ts.department = :dept
              AND ts.year = :yr
              AND ts.section = :sec
              AND ts.effective_from <= :ws
              AND (ts.effective_to IS NULL OR ts.effective_to >= :ws)
            ORDER BY ts.day_of_week, ts.period
        """
        ),
        {
            "dept": department_code.upper(),
            "yr": year,
            "sec": section.upper(),
            "ws": week_start,
        },
    )
    slots = result.mappings().all()

    # Get holidays for the week
    holidays_result = await db.execute(
        text(
            """
            SELECT holiday_date, name, type FROM holidays
            WHERE holiday_date >= :ws AND holiday_date <= :we
        """
        ),
        {"ws": week_start, "we": week_end},
    )
    holiday_rows = holidays_result.mappings().all()
    holidays = [
        {
            "date": h["holiday_date"].isoformat(),
            "name": h["name"],
            "type": h["type"],
        }
        for h in holiday_rows
    ]
    holiday_dates = {h["holiday_date"] for h in holiday_rows}

    # Build day-by-day grid
    days = []
    for i in range(6):  # Mon-Sat
        current_date = week_start + timedelta(days=i)
        dow = i + 1  # 1=Mon
        day_slots = [
            {
                "period_number": s["period_number"],
                "start_time": str(s["start_time"])[:5],
                "end_time": str(s["end_time"])[:5],
                "subject_code": s["subject_code"],
                "subject_name": s["subject_name"],
                "faculty_name": s["faculty_name"],
                "room": s["room_id"],
                "session_type": s["session_type"] or "L",
            }
            for s in slots
            if s["day_of_week"] == dow
        ]
        days.append(
            {
                "date": current_date.isoformat(),
                "day_name": DAY_NAMES_V2.get(dow, str(dow)),
                "day_of_week": dow,
                "is_holiday": current_date in holiday_dates,
                "periods": day_slots,
            }
        )

    return {
        "department_code": department_code.upper(),
        "year": year,
        "section": section.upper(),
        "week_start": week_start.isoformat(),
        "days": days,
        "holidays": holidays,
    }
