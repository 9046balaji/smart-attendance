from datetime import date
from uuid import UUID

from app.core.database import get_db
from app.core.runtime import get_redis
from app.core.security import derive_session_ble_key, require_role, write_audit_log
from app.models.schemas import SessionCreateIn, SessionOut, SessionSubstituteIn
from app.services.attendance.summary import compute_absent_insertions, invalidate_summary_cache
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Sessions"])


@router.get("/api/v1/sessions", response_model=list[SessionOut])
async def list_sessions(
    room_id: str | None = None,
    target_date: date | None = Query(None, alias="date"),
    department: str | None = None,
    year: int | None = None,
    section: str | None = None,
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    conditions: list[str] = []
    params: dict = {"limit": limit, "offset": offset}

    if room_id:
        conditions.append("s.room_id = :room_id")
        params["room_id"] = room_id
    if target_date:
        conditions.append("s.started_at::date = :target_date")
        params["target_date"] = target_date
    if department:
        conditions.append(
            """
            (
                ts.department = :dept
                OR (
                    ts.id IS NULL
                    AND (
                        s.department = :dept
                        OR EXISTS (
                            SELECT 1 FROM departments d
                            WHERE d.id = s.department_id AND d.code = :dept
                        )
                    )
                )
            )
            """
        )
        params["dept"] = department
    if year is not None:
        conditions.append("(ts.year = :year OR (ts.id IS NULL AND s.year = :year))")
        params["year"] = year
    if section:
        conditions.append("(ts.section = :sec OR (ts.id IS NULL AND s.section = :sec))")
        params["sec"] = section

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    result = await db.execute(
        text(
            f"""
            SELECT s.id, s.room_id, s.class_id, s.subject,
                   s.started_at, s.ended_at, s.substitute_faculty_id,
                   COUNT(ae.id) AS event_count
            FROM sessions s
            LEFT JOIN timetable_slots ts ON ts.id = s.timetable_slot_id
            LEFT JOIN attendance_events ae
                ON ae.session_id = s.id::text
               AND ae.created_at BETWEEN s.started_at
                                      AND COALESCE(s.ended_at, NOW())
            {where}
            GROUP BY s.id
            ORDER BY s.started_at DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    )
    rows = result.mappings().all()
    return [
        SessionOut(
            id=str(r["id"]),
            ble_key=derive_session_ble_key(str(r["id"])),
            substitute_faculty_id=r["substitute_faculty_id"],
            **{k: r[k] for k in r.keys() if k not in ("id", "substitute_faculty_id")}
        )
        for r in rows
    ]


@router.post("/api/v1/sessions", response_model=SessionOut, status_code=201)
async def create_session(
    body: SessionCreateIn,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        text(
            """
            INSERT INTO sessions (room_id, class_id, subject, started_at)
            VALUES (:room_id, :class_id, :subject, NOW())
            RETURNING id, room_id, class_id, subject, started_at, ended_at, substitute_faculty_id
            """
        ),
        {"room_id": body.room_id, "class_id": body.class_id, "subject": body.subject},
    )
    row = result.mappings().first()
    await db.commit()
    return SessionOut(
        id=str(row["id"]),
        event_count=0,
        ble_key=derive_session_ble_key(str(row["id"])),
        substitute_faculty_id=row["substitute_faculty_id"],
        **{k: row[k] for k in row.keys() if k not in ("id", "substitute_faculty_id")}
    )


@router.patch("/api/v1/sessions/{session_id}/start", response_model=SessionOut)
async def start_session(
    session_id: UUID,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Manually start a scheduled/existing session."""
    result = await db.execute(
        text(
            """
            UPDATE sessions 
            SET status = 'ongoing', started_at = NOW(), ended_at = NULL
            WHERE id = :sid
            RETURNING id, room_id, class_id, subject, started_at, ended_at, substitute_faculty_id
            """
        ),
        {"sid": session_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    await db.commit()
    return SessionOut(
        id=str(row["id"]),
        room_id=row["room_id"],
        class_id=row["class_id"],
        subject=row["subject"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
        event_count=0,
        ble_key=derive_session_ble_key(str(row["id"])),
        substitute_faculty_id=row["substitute_faculty_id"]
    )


@router.patch("/api/v1/sessions/{session_id}/end")
async def end_session(
    session_id: UUID,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Manually end a session and backfill absent records."""
    result = await db.execute(
        text(
            """
            UPDATE sessions SET ended_at = NOW()
            WHERE id = :sid AND ended_at IS NULL
            RETURNING id, class_id, timetable_slot_id
            """
        ),
        {"sid": session_id},
    )
    row = result.mappings().first()
    if not row:
        raise HTTPException(404, "Session not found or already ended")

    await db.commit()

    absent_count = await compute_absent_insertions(db, session_id)

    if row["timetable_slot_id"]:
        ts_result = await db.execute(
            text(
                "SELECT department, year, section FROM timetable_slots WHERE id = :tsid"
            ),
            {"tsid": row["timetable_slot_id"]},
        )
        ts_row = ts_result.mappings().first()
        if ts_row:
            redis = await get_redis()
            await invalidate_summary_cache(
                redis, ts_row["department"], ts_row["year"], ts_row["section"]
            )

    await write_audit_log(
        db,
        current_user["id"],
        "session_end",
        "sessions",
        resource_id=str(session_id),
        request=request,
    )
    await db.commit()

    return {
        "status": "ended",
        "session_id": str(session_id),
        "absent_records_inserted": absent_count,
    }


@router.get("/api/v1/sessions/{session_id}/attendance")
async def session_attendance(
    session_id: UUID,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    """Return attendance records for a specific session."""
    result = await db.execute(
        text(
            """
            SELECT fa.id, fa.student_id, s.name AS student_name,
                     fa.status, fa.marked_via AS source,
                   COALESCE(ae.confidence, 0) AS confidence,
                   fa.marked_at
                 FROM attendance_records fa
            JOIN students s ON s.id = fa.student_id
            LEFT JOIN LATERAL (
                SELECT confidence FROM attendance_events
                WHERE student_id = fa.student_id
                  AND session_id = CAST(:sid_text AS text)
                ORDER BY created_at DESC LIMIT 1
            ) ae ON TRUE
            WHERE fa.session_id = :sid
            ORDER BY s.name
            """
        ),
        {"sid": str(session_id), "sid_text": str(session_id)},
    )
    rows = result.mappings().all()
    return {
        "session_id": str(session_id),
        "total": len(rows),
        "records": [dict(r) for r in rows],
    }


@router.patch("/api/v1/sessions/{session_id}/substitute", response_model=SessionOut)
async def assign_substitute_faculty(
    session_id: UUID,
    body: SessionSubstituteIn,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Assign or clear a substitute faculty member for a session."""
    # Check if session exists
    check = await db.execute(
        text("SELECT id FROM sessions WHERE id = :sid"),
        {"sid": session_id},
    )
    if not check.mappings().first():
        raise HTTPException(status_code=404, detail="Session not found")

    result = await db.execute(
        text(
            """
            UPDATE sessions
            SET substitute_faculty_id = :sub_id
            WHERE id = :sid
            RETURNING id, room_id, class_id, subject, started_at, ended_at, substitute_faculty_id
            """
        ),
        {
            "sid": session_id,
            "sub_id": body.substitute_faculty_id,
        },
    )
    row = result.mappings().first()
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "session_assign_substitute",
        "sessions",
        resource_id=str(session_id),
        details={"substitute_faculty_id": str(body.substitute_faculty_id) if body.substitute_faculty_id else None},
        request=request,
    )
    await db.commit()

    return SessionOut(
        id=str(row["id"]),
        room_id=row["room_id"],
        class_id=row["class_id"],
        subject=row["subject"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
        event_count=0,
        ble_key=derive_session_ble_key(str(row["id"])),
        substitute_faculty_id=row["substitute_faculty_id"]
    )
