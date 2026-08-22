"""
Timetable Import & Auto-Session Automation — Doc 07

Parses ACSE-style XLSX timetables, stores slots in PostgreSQL,
auto-creates class sessions from the timetable, and runs a background
scheduler that opens / closes sessions in real time.
"""

import asyncio
import logging
import re
from datetime import date, datetime
from io import BytesIO

from app.core.constants import DAY_MAP_V2, IST, PERIOD_TIMES, python_weekday_to_dow
from app.models.schemas import (
    SyncSessionsResponse,
    TimetableSlotCreate,
    TodayScheduleResponse,
    TodayScheduleSlot,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# ── Constants ────────────────────────────────────────────────────────────────

DAY_MAP = DAY_MAP_V2

ROMAN_MAP: dict[str, int] = {"II": 2, "III": 3, "IV": 4}

# ═══════════════════════════════════════════════════════════════════════════════
#  1.  XLSX Parser
# ═══════════════════════════════════════════════════════════════════════════════


def _cell_value(ws, row: int, col: int, merged_ranges) -> str | None:
    """Return the effective cell value, resolving merged cells."""
    from openpyxl.utils import get_column_letter

    cell_coord = f"{get_column_letter(col)}{row}"

    for mr in merged_ranges:
        if cell_coord in mr:
            top_left = ws.cell(row=mr.min_row, column=mr.min_col)
            return str(top_left.value).strip() if top_left.value is not None else None

    val = ws.cell(row=row, column=col).value
    return str(val).strip() if val is not None else None


def _is_merged_multi_period(ws, row: int, col: int, merged_ranges) -> bool:
    """Check if a cell is part of a merge spanning multiple columns (lab block)."""
    from openpyxl.utils import get_column_letter

    cell_coord = f"{get_column_letter(col)}{row}"
    for mr in merged_ranges:
        if cell_coord in mr and (mr.max_col - mr.min_col) >= 1:
            return True
    return False


def _parse_cell(raw: str | None) -> tuple[str | None, str | None]:
    """Parse a timetable cell into (subject_name, room_id).

    Cell formats:
        "ML\\n614A"  -> ("ML", "614A")
        "SPORTS"     -> ("SPORTS", None)
        "LIB"        -> ("LIB", "LIBRARY")
        None / ""    -> (None, None)
    """
    if not raw or not raw.strip():
        return None, None

    raw = raw.strip()

    if raw.upper() in ("BREAK", "LUNCH", ""):
        return None, None

    parts = re.split(r"\n", raw)
    subject = parts[0].strip() if parts else None
    room = parts[1].strip() if len(parts) > 1 and parts[1].strip() else None

    if not subject:
        return None, None

    if subject.upper() == "SPORTS":
        return "SPORTS", None
    if subject.upper() == "LIB":
        return "LIB", "LIBRARY"

    return subject, room


def parse_timetable_xlsx(
    file_bytes: bytes, effective_from: date
) -> tuple[list[TimetableSlotCreate], list[str]]:
    """Parse an ACSE-style XLSX timetable workbook.

    Returns (slots, warnings).  Never raises on a single bad sheet —
    logs a warning and continues.
    """
    from openpyxl import load_workbook

    wb = load_workbook(filename=BytesIO(file_bytes), data_only=True, read_only=False)
    all_slots: list[TimetableSlotCreate] = []
    warnings: list[str] = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        try:
            slots_for_sheet = _parse_sheet(ws, sheet_name, effective_from, warnings)
            all_slots.extend(slots_for_sheet)
        except Exception as exc:
            warnings.append(f"Sheet '{sheet_name}': parse error — {exc}")
            logger.warning("Failed to parse sheet '%s': %s", sheet_name, exc)

    wb.close()

    # Post-parse validation: duplicate check
    seen: set[tuple] = set()
    deduped: list[TimetableSlotCreate] = []
    for s in all_slots:
        key = (
            s.department,
            s.year,
            s.section,
            s.day_of_week,
            s.period,
            s.effective_from,
        )
        if key in seen:
            warnings.append(
                f"Duplicate slot skipped: {s.department} Y{s.year}-{s.section} "
                f"day={s.day_of_week} period={s.period}"
            )
            continue
        seen.add(key)
        deduped.append(s)

    return deduped, warnings


def _parse_sheet(
    ws, sheet_name: str, effective_from: date, warnings: list[str]
) -> list[TimetableSlotCreate]:
    """Parse a single worksheet into TimetableSlotCreate records."""
    merged_ranges = list(ws.merged_cells.ranges)

    # ── Extract department from Row 1 ────────────────────────────────────
    row1 = str(ws.cell(row=1, column=1).value or "")
    dept_match = re.search(r"DEPARTMENT\s+OF.*?\((\w+)\)", row1, re.IGNORECASE)
    if not dept_match:
        dept_match = re.search(
            r"\b(AIML|CS|CSE|IOT|DS|CSBS|IT|ECE|EEE|ME|CE)\b",
            sheet_name,
            re.IGNORECASE,
        )
    department = (
        dept_match.group(1).upper() if dept_match else sheet_name.strip().upper()
    )

    # ── Extract year + section from early rows ───────────────────────────
    year_int: int | None = None
    section: str | None = None

    for r in range(2, min(6, ws.max_row + 1)):
        header_val = str(ws.cell(row=r, column=1).value or "")
        if not header_val.strip():
            continue
        ys_match = re.search(
            r"\b(II|III|IV)\b.*?[-(\s]\s*([A-G])\s*[)]?",
            header_val,
            re.IGNORECASE,
        )
        if ys_match:
            year_int = ROMAN_MAP.get(ys_match.group(1).upper())
            section = ys_match.group(2).upper()
            break

    if year_int is None or section is None:
        warnings.append(
            f"Sheet '{sheet_name}': could not extract year/section — skipping"
        )
        return []

    # ── Find header row (contains day names) ─────────────────────────────
    header_row: int | None = None
    for r in range(1, min(15, ws.max_row + 1)):
        cell_val = str(ws.cell(row=r, column=1).value or "").strip().upper()
        if cell_val in ("DAY", "DAYS"):
            header_row = r
            break
        for c in range(1, ws.max_column + 1):
            v = str(ws.cell(row=r, column=c).value or "").strip().upper()
            if v in DAY_MAP:
                header_row = r
                break
        if header_row is not None:
            break

    if header_row is None:
        warnings.append(f"Sheet '{sheet_name}': no header/day row found — skipping")
        return []

    # ── Build period -> column map from header ───────────────────────────
    period_col_map: dict[int, int] = {}  # column_index -> period_number

    label_row = header_row
    first_cell = str(ws.cell(row=header_row, column=1).value or "").strip().upper()
    if first_cell in DAY_MAP:
        label_row = header_row - 1 if header_row > 1 else header_row

    roman_period_map = {
        "I": 1,
        "II": 2,
        "III": 3,
        "IV": 4,
        "V": 5,
        "VI": 6,
        "VII": 7,
        "VIII": 8,
    }

    for c in range(2, ws.max_column + 1):
        raw = str(ws.cell(row=label_row, column=c).value or "").strip().upper()
        if not raw:
            continue
        if "BREAK" in raw or "LUNCH" in raw:
            continue

        match = re.match(r"^(VIII|VII|VI|V|IV|III|II|I)\b", raw)
        if match:
            pnum = roman_period_map.get(match.group(1))
            if pnum:
                period_col_map[c] = pnum
                continue

        digit_match = re.match(r"^(\d)\b", raw)
        if digit_match:
            d = int(digit_match.group(1))
            if 1 <= d <= 8:
                period_col_map[c] = d

    if not period_col_map:
        for idx, p in enumerate(range(1, 9), start=2):
            period_col_map[idx] = p
        warnings.append(
            f"Sheet '{sheet_name}': could not parse period headers — using positional fallback"
        )

    # ── Determine first data row ─────────────────────────────────────────
    first_data_row = header_row
    if first_cell not in DAY_MAP:
        first_data_row = header_row + 1

    # ── Parse day rows ───────────────────────────────────────────────────
    slots: list[TimetableSlotCreate] = []
    sheet_slot_count = 0

    for r in range(first_data_row, min(first_data_row + 10, ws.max_row + 1)):
        day_cell = str(ws.cell(row=r, column=1).value or "").strip().upper()
        day_key = None
        for dk in DAY_MAP:
            if day_cell.startswith(dk):
                day_key = dk
                break
        if day_key is None:
            continue

        dow = DAY_MAP[day_key]

        for col, period_num in period_col_map.items():
            raw_val = _cell_value(ws, r, col, merged_ranges)
            is_lab = _is_merged_multi_period(ws, r, col, merged_ranges)

            subject, room = _parse_cell(raw_val)
            if subject is None:
                continue

            times = PERIOD_TIMES.get(period_num)
            if not times:
                continue

            slots.append(
                TimetableSlotCreate(
                    department=department,
                    year=year_int,
                    section=section,
                    day_of_week=dow,
                    period=period_num,
                    start_time=times[0],
                    end_time=times[1],
                    subject_name=subject,
                    room_id=room,
                    is_lab=is_lab,
                    effective_from=effective_from,
                )
            )
            sheet_slot_count += 1

    if sheet_slot_count == 0:
        warnings.append(f"Sheet '{sheet_name}': 0 slots parsed")

    return slots


# ═══════════════════════════════════════════════════════════════════════════════
#  2.  Upsert timetable slots
# ═══════════════════════════════════════════════════════════════════════════════


async def upsert_timetable_slots(
    db: AsyncSession, slots: list[TimetableSlotCreate]
) -> int:
    """Insert or update timetable_slots using ON CONFLICT upsert.

    Returns the number of rows upserted.
    """
    if not slots:
        return 0

    count = 0
    for s in slots:
        await db.execute(
            text(
                """
                INSERT INTO timetable_slots
                    (department, year, section, day_of_week, period,
                     start_time, end_time, subject_code, subject_name,
                     room_id, faculty_name, is_lab, effective_from)
                VALUES
                    (:department, :year, :section, :day_of_week, :period,
                     CAST(:start_time AS time), CAST(:end_time AS time), :subject_code, :subject_name,
                     :room_id, :faculty_name, :is_lab, :effective_from)
                ON CONFLICT (department, year, section, day_of_week, period, effective_from)
                DO UPDATE SET
                    start_time    = EXCLUDED.start_time,
                    end_time      = EXCLUDED.end_time,
                    subject_code  = EXCLUDED.subject_code,
                    subject_name  = EXCLUDED.subject_name,
                    room_id       = EXCLUDED.room_id,
                    faculty_name  = EXCLUDED.faculty_name,
                    is_lab        = EXCLUDED.is_lab
            """
            ),
            {
                "department": s.department,
                "year": s.year,
                "section": s.section,
                "day_of_week": s.day_of_week,
                "period": s.period,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "subject_code": s.subject_code,
                "subject_name": s.subject_name,
                "room_id": s.room_id,
                "faculty_name": s.faculty_name,
                "is_lab": s.is_lab,
                "effective_from": s.effective_from,
            },
        )
        count += 1

    await db.commit()
    return count


# ═══════════════════════════════════════════════════════════════════════════════
#  3.  Get today's schedule
# ═══════════════════════════════════════════════════════════════════════════════


async def get_today_schedule(
    db: AsyncSession,
    department: str,
    year: int,
    section: str,
) -> TodayScheduleResponse:
    """Return today's timetable for a section, with linked session info."""
    now = datetime.now(tz=IST)
    today = now.date()
    dow = python_weekday_to_dow(today.weekday())

    result = await db.execute(
        text(
            """
            SELECT ts.period, ts.start_time, ts.end_time,
                   ts.subject_name, ts.room_id, ts.faculty_name,
                   s.id AS session_id, s.started_at, s.ended_at
            FROM timetable_slots ts
            LEFT JOIN sessions s
                ON s.timetable_slot_id = ts.id
               AND s.started_at::date = :today
            WHERE ts.department = :dept
              AND ts.year       = :year
              AND ts.section    = :sec
              AND ts.day_of_week = :dow
              AND ts.effective_to IS NULL
            ORDER BY ts.period
        """
        ),
        {"dept": department, "year": year, "sec": section, "dow": dow, "today": today},
    )

    periods: list[TodayScheduleSlot] = []
    for row in result.mappings().all():
        if row["session_id"] is None:
            status = None
        elif row["ended_at"] is not None:
            status = "ended"
        elif row["started_at"] is not None:
            started_at = row["started_at"]
            if getattr(started_at, "tzinfo", None) is None:
                started_at = started_at.replace(tzinfo=IST)
            status = "pending" if started_at > now else "active"
        else:
            status = "active"

        periods.append(
            TodayScheduleSlot(
                period=row["period"],
                start_time=str(row["start_time"])[:5],
                end_time=str(row["end_time"])[:5],
                subject=row["subject_name"],
                room_id=row["room_id"],
                faculty=row["faculty_name"],
                session_id=str(row["session_id"]) if row["session_id"] else None,
                session_status=status,
            )
        )

    return TodayScheduleResponse(
        date=today,
        day=today.strftime("%A"),
        section=f"{_int_to_roman(year)} {department}-{section}",
        periods=periods,
    )


def _int_to_roman(n: int) -> str:
    return {2: "II", 3: "III", 4: "IV"}.get(n, str(n))


# ═══════════════════════════════════════════════════════════════════════════════
#  4.  Create sessions from timetable
# ═══════════════════════════════════════════════════════════════════════════════


async def create_sessions_from_timetable(
    db: AsyncSession,
    target_date: date,
    department: str | None = None,
    year: int | None = None,
    section: str | None = None,
) -> SyncSessionsResponse:
    """Create class sessions for every timetable slot on *target_date*.

    Skips slots that already have a session for that date (idempotent).
    """
    dow = python_weekday_to_dow(target_date.weekday())

    conditions = ["ts.day_of_week = :dow", "ts.effective_to IS NULL"]
    params: dict = {"dow": dow, "today": target_date}

    if department:
        conditions.append("ts.department = :dept")
        params["dept"] = department
    if year is not None:
        conditions.append("ts.year = :year")
        params["year"] = year
    if section:
        conditions.append("ts.section = :sec")
        params["sec"] = section

    where_clause = " AND ".join(conditions)

    result = await db.execute(
        text(
            f"""
            SELECT ts.*
            FROM timetable_slots ts
            LEFT JOIN sessions s
                ON s.timetable_slot_id = ts.id
               AND cast(timezone('Asia/Kolkata', s.started_at) as date) = :today
            WHERE {where_clause}
              AND s.id IS NULL
        """
        ),
        params,
    )
    slots_to_create = result.mappings().all()

    created = 0
    details: list[dict] = []

    for slot in slots_to_create:
        start_dt = datetime.combine(target_date, slot["start_time"], tzinfo=IST)

        class_id = f"{slot['department']}-{slot['year']}{slot['section']}"

        row = await db.execute(
            text(
                """
                INSERT INTO sessions
                    (room_id, class_id, subject, started_at, ended_at, timetable_slot_id,
                     department_id, year, section, session_date, subject_id, faculty_id,
                     room_id_fk, session_type, campus_id, status)
                VALUES
                    (:room_id, :class_id, :subject, :started_at, :ended_at, :ts_id,
                     :dept_id, :yr, :sec, :sd, :subj_id, :fac_id,
                     :room_fk, :stype, :camp_id, 'ongoing')
                RETURNING id
            """
            ),
            {
                "room_id": slot["room_id"] or "TBD",
                "class_id": class_id,
                "subject": slot["subject_name"],
                "started_at": start_dt,
                "ended_at": None,
                "ts_id": slot["id"],
                "dept_id": slot.get("department_id"),
                "yr": slot.get("year"),
                "sec": slot.get("section"),
                "sd": target_date,
                "subj_id": slot.get("subject_id"),
                "fac_id": slot.get("faculty_id"),
                "room_fk": slot.get("room_id_fk"),
                "stype": slot.get("session_type") or "L",
                "camp_id": slot.get("campus_id"),
            },
        )
        session_id = row.scalar()
        created += 1
        details.append(
            {
                "session_id": str(session_id),
                "subject": slot["subject_name"],
                "room_id": slot["room_id"],
                "start_time": str(slot["start_time"])[:5],
                "timetable_slot_id": slot["id"],
            }
        )

    # Count skipped (already had sessions)
    total_result = await db.execute(
        text(
            f"""
            SELECT COUNT(*) FROM timetable_slots ts
            WHERE {where_clause}
        """
        ),
        params,
    )
    total_slots = total_result.scalar() or 0
    skipped = total_slots - created

    await db.commit()

    return SyncSessionsResponse(
        sessions_created=created,
        sessions_skipped=skipped,
        details=details,
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  5.  Background session scheduler
# ═══════════════════════════════════════════════════════════════════════════════


async def session_scheduler() -> None:
    """Background coroutine that auto-creates and auto-closes sessions.

    Runs every 60 seconds:
      - Creates sessions for timetable slots starting within the next 5 minutes.
      - Sets ended_at on sessions whose slot end_time has passed.
    """
    from app.core.database import async_session_factory

    logger.info("Session scheduler started (IST timezone)")

    while True:
        try:
            now = datetime.now(tz=IST)
            today = now.date()
            dow = python_weekday_to_dow(today.weekday())
            now_time = now.time()

            async with async_session_factory() as db:
                # ── Auto-create sessions for upcoming periods ────────
                upcoming = await db.execute(
                    text(
                        """
                        SELECT ts.* FROM timetable_slots ts
                        LEFT JOIN sessions s
                            ON s.timetable_slot_id = ts.id
                           AND cast(timezone('Asia/Kolkata', s.started_at) as date) = :today
                        WHERE ts.day_of_week = :dow
                          AND ts.effective_from <= :today
                          AND ts.effective_to IS NULL
                                                    AND ts.start_time >= cast(:now_time as time)
                          AND ts.start_time <= cast(:now_time as time) + INTERVAL '5 minutes'
                          AND s.id IS NULL
                    """
                    ),
                    {
                        "today": today,
                        "dow": dow,
                        "now_time": now_time.replace(microsecond=0),
                    },
                )

                for slot in upcoming.mappings().all():
                    start_dt = datetime.combine(today, slot["start_time"], tzinfo=IST)
                    class_id = f"{slot['department']}-{slot['year']}{slot['section']}"

                    await db.execute(
                        text(
                            """
                            INSERT INTO sessions
                                (room_id, class_id, subject, started_at, ended_at, timetable_slot_id,
                                 department_id, year, section, session_date, subject_id, faculty_id,
                                 room_id_fk, session_type, campus_id, status)
                            VALUES
                                (:room_id, :class_id, :subject, :started_at, :ended_at, :ts_id,
                                 :dept_id, :yr, :sec, :sd, :subj_id, :fac_id,
                                 :room_fk, :stype, :camp_id, 'ongoing')
                        """
                        ),
                        {
                            "room_id": slot["room_id"] or "TBD",
                            "class_id": class_id,
                            "subject": slot["subject_name"],
                            "started_at": start_dt,
                            "ended_at": None,
                            "ts_id": slot["id"],
                            "dept_id": slot.get("department_id"),
                            "yr": slot.get("year"),
                            "sec": slot.get("section"),
                            "sd": today,
                            "subj_id": slot.get("subject_id"),
                            "fac_id": slot.get("faculty_id"),
                            "room_fk": slot.get("room_id_fk"),
                            "stype": slot.get("session_type") or "L",
                            "camp_id": slot.get("campus_id"),
                        },
                    )
                    logger.info(
                        "Auto-created session: %s %s period %s (%s)",
                        class_id,
                        slot["subject_name"],
                        slot["period"],
                        slot["start_time"],
                    )

                # ── Auto-close past sessions ─────────────────────────
                closed = await db.execute(
                    text(
                        """
                        UPDATE sessions SET ended_at = NOW(), status = 'completed'
                        WHERE ended_at IS NULL
                          AND cast(timezone('Asia/Kolkata', started_at) as date) = :today
                          AND timetable_slot_id IS NOT NULL
                          AND timetable_slot_id IN (
                              SELECT id FROM timetable_slots
                              WHERE end_time < cast(:now_time as time)
                          )
                        RETURNING id
                    """
                    ),
                    {"today": today, "now_time": now_time.replace(microsecond=0)},
                )
                closed_ids = [str(r[0]) for r in closed.fetchall()]

                # Persist scheduler-created/closed sessions before any backfill work.
                await db.commit()

                if closed_ids:
                    logger.info(
                        "Auto-closed %d session(s): %s", len(closed_ids), closed_ids
                    )
                    # Backfill absent records for each closed session
                    from uuid import UUID as _UUID

                    from app.services.attendance.summary import compute_absent_insertions

                    for sid in closed_ids:
                        try:
                            async with async_session_factory() as backfill_db:
                                count = await compute_absent_insertions(
                                    backfill_db, _UUID(sid)
                                )
                            logger.info(
                                "Inserted %d absent records for session %s", count, sid
                            )
                        except Exception as exc:
                            logger.error(
                                "Failed absent backfill for session %s: %s", sid, exc
                            )

        except asyncio.CancelledError:
            logger.info("Session scheduler cancelled")
            break
        except Exception as exc:
            logger.error("Session scheduler error: %s", exc)

        await asyncio.sleep(60)
