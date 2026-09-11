import hashlib
import json
import logging
from datetime import date, datetime, time, timedelta

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limiter import limiter
from app.core.runtime import get_redis
from app.core.security import (
    require_role,
    verify_edge_api_key,
    verify_event_signature,
    write_audit_log,
)
from app.models.schemas import (
    AttendanceEventIn,
    AttendanceEventOut,
    AttendanceOverrideIn,
    AttendanceOverrideOut,
)
from app.services.attendance.summary import invalidate_summary_cache
# Deferred: importing this report module executes its module-level openpyxl
# style constants (Font/PatternFill/...), which pulls in openpyxl -- ~31 MB
# and 0.4s -- in every uvicorn worker at startup, for an endpoint most
# workers never serve. The call sites already run inside asyncio.to_thread,
# so the first import happens off the event loop too.
from app.core.lazy import lazy_callable

generate_xlsx = lazy_callable("app.services.reporting.report", "generate_xlsx")
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Webhook"])


def _build_event_hash(event: AttendanceEventIn) -> str:
    key = "|".join(
        [
            event.device_id,
            event.room_id,
            event.student_id,
            event.session_id,
            event.camera_id or "",
            f"{float(event.timestamp):.6f}",
        ]
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


async def resolve_session_uuid(
    db: AsyncSession, edge_session_id: str, room_id: str, device_id: str
) -> str | None:
    """Resolve an edge session ID string to a database session UUID.
    
    If no session exists, dynamically creates a completed/active session.
    """
    if not edge_session_id:
        return None

    # 1. If it's already a valid UUID
    try:
        from uuid import UUID
        UUID(edge_session_id)
        return edge_session_id
    except ValueError:
        pass

    # 2. Format 2: free_run_YYYY-MM-DD, or free_run_auto -> today.
    # An edge node that cannot know a real session id sends the config default
    # free_run_auto; a non-date suffix (including "auto") resolves to today so
    # the event still lands in a real session and populates attendance_records.
    if edge_session_id.startswith("free_run_"):
        date_str = edge_session_id.rsplit("_", maxsplit=1)[-1]
        try:
            session_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            session_date = datetime.now().date()

        result = await db.execute(
            text(
                """
                SELECT id FROM sessions
                WHERE class_id = 'FREE_RUN'
                  AND session_date = :sd
                  AND room_id = :rid
                LIMIT 1
                """
            ),
            {"sd": session_date, "rid": room_id},
        )
        row = result.first()
        if row:
            return str(row[0])

        insert_result = await db.execute(
            text(
                """
                INSERT INTO sessions (room_id, class_id, subject, started_at, session_date, status)
                VALUES (:rid, 'FREE_RUN', 'FREE_RUN', NOW(), :sd, 'completed')
                RETURNING id
                """
            ),
            {"rid": room_id, "sd": session_date},
        )
        await db.commit()
        return str(insert_result.scalar())

    # Format 1: class_id_subject_YYYY-MM-DDThh:mm
    parts = edge_session_id.rsplit("_", 1)
    if len(parts) != 2:
        return None
    class_and_subject, date_and_time = parts
    
    class_parts = class_and_subject.split("_", 1)
    if len(class_parts) != 2:
        return None
    class_id, subject = class_parts

    if "T" not in date_and_time:
        return None
    date_str, time_str = date_and_time.split("T")
    try:
        session_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None

    cleaned_class_id = class_id.replace("-", "").upper()

    result = await db.execute(
        text(
            """
            SELECT id FROM sessions
            WHERE (
                UPPER(class_id) = :class_id
                OR UPPER(REPLACE(class_id, '-', '')) = :cleaned_class_id
            )
            AND session_date = :sd
            LIMIT 1
            """
        ),
        {"class_id": class_id.upper(), "cleaned_class_id": cleaned_class_id, "sd": session_date},
    )
    row = result.first()
    if row:
        return str(row[0])

    # No session exists: dynamically create a session
    insert_result = await db.execute(
        text(
            """
            INSERT INTO sessions (room_id, class_id, subject, started_at, session_date, status)
            VALUES (:rid, :class_id, :subject, NOW(), :sd, 'completed')
            RETURNING id
            """
        ),
        {"rid": room_id, "class_id": class_id, "subject": subject, "sd": session_date},
    )
    await db.commit()
    return str(insert_result.scalar())


@router.post("/api/v1/attendance/event", status_code=201)
@limiter.limit(settings.RATE_LIMIT_EVENTS)
async def receive_event(
    request: Request,  # required by slowapi for rate-limit key extraction
    event: AttendanceEventIn,
    edge_key=Depends(verify_edge_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Webhook endpoint for edge nodes to POST attendance events."""
    if (event.edge_sig_algo or "HMAC-SHA256") != "HMAC-SHA256":
        raise HTTPException(
            status_code=401, detail="Unsupported edge signature algorithm"
        )

    evt_payload = event.model_dump(exclude_none=True)
    if not verify_event_signature(
        payload=evt_payload,
        key_material=str(edge_key["api_key"]),
        signature=event.edge_signature or "",
    ):
        raise HTTPException(status_code=401, detail="Invalid event signature")

    event_hash = event.event_hash or _build_event_hash(event)
    fallback_name = event.student_name or event.student_id

    # Resolve UUID for the session
    session_uuid = await resolve_session_uuid(
        db, event.session_id, event.room_id, event.device_id
    )

    await db.execute(
        text(
            """
            INSERT INTO students (id, name, is_from_edge_event)
            VALUES (:id, :name, TRUE)
            ON CONFLICT (id) DO NOTHING
            """
        ),
        {"id": event.student_id, "name": fallback_name},
    )

    # Use resolved UUID in attendance_events
    await db.execute(
        text(
            """
            INSERT INTO attendance_events
                (device_id, room_id, student_id, session_id,
                 confidence, camera_id, created_at, event_hash)
            VALUES
                (:device_id, :room_id, :student_id, :session_id,
                 :confidence, :camera_id, to_timestamp(:ts), :event_hash)
            ON CONFLICT (event_hash) DO UPDATE SET
                confidence = GREATEST(
                    COALESCE(attendance_events.confidence, -1),
                    COALESCE(EXCLUDED.confidence, -1)
                )
            """
        ),
        {
            "device_id": event.device_id,
            "room_id": event.room_id,
            "student_id": event.student_id,
            "session_id": session_uuid or event.session_id,
            "confidence": event.confidence,
            "camera_id": event.camera_id,
            "ts": event.timestamp,
            "event_hash": event_hash,
        },
    )

    # Also upsert into consolidated attendance_records
    if session_uuid:
        await db.execute(
            text(
                """
                INSERT INTO attendance_records (
                    student_id, session_id, status,
                    marked_via, face_confidence, marked_at, updated_at
                )
                VALUES (
                    :student_id, CAST(:session_id AS uuid), 'present',
                    'face_recognition', :confidence, NOW(), NOW()
                )
                ON CONFLICT (student_id, session_id) DO UPDATE SET
                    status = 'present',
                    marked_via = 'face_recognition',
                    face_confidence = GREATEST(
                        COALESCE(attendance_records.face_confidence, 0),
                        COALESCE(EXCLUDED.face_confidence, 0)
                    ),
                    updated_at = NOW()
                """
            ),
            {
                "student_id": event.student_id,
                "session_id": session_uuid,
                "confidence": event.confidence,
            },
        )

    await db.execute(
        text(
            """
            INSERT INTO edge_nodes (device_id, room_id, last_seen)
            VALUES (:did, :rid, NOW())
            ON CONFLICT (device_id) DO UPDATE SET last_seen = NOW()
            """
        ),
        {"did": event.device_id, "rid": event.room_id},
    )

    await db.commit()

    # Notify live dashboards: realtime_ws subscribes to the "attendance_events"
    # pub/sub channel. Best-effort — a Redis hiccup must never fail an event
    # that has already been persisted.
    try:
        redis = await get_redis()
        await redis.publish(
            "attendance_events",
            json.dumps(
                {
                    "device_id": event.device_id,
                    "room_id": event.room_id,
                    "student_id": event.student_id,
                    "student_name": fallback_name,
                    "session_id": event.session_id,
                    "confidence": event.confidence,
                    "camera_id": event.camera_id,
                    "created_at": datetime.utcnow().isoformat(),
                }
            ),
        )
    except Exception:
        logger.warning("attendance_events pub/sub publish failed", exc_info=True)

    return {"status": "accepted", "student_id": event.student_id}


@router.get("/api/v1/attendance/events", response_model=list[AttendanceEventOut])
async def list_events(
    date_from: date | None = None,
    date_to: date | None = None,
    room_id: str | None = None,
    student_id: str | None = None,
    session_id: str | None = None,
    limit: int = Query(default=200, le=1000),
    offset: int = 0,
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    conditions: list[str] = []
    params: dict = {"limit": limit, "offset": offset}

    if date_from:
        conditions.append("ae.created_at >= :date_from")
        params["date_from"] = datetime.combine(date_from, time.min)
    if date_to:
        conditions.append("ae.created_at < :date_to")
        params["date_to"] = datetime.combine(date_to + timedelta(days=1), time.min)
    if room_id:
        conditions.append("ae.room_id = :room_id")
        params["room_id"] = room_id
    if student_id:
        conditions.append("ae.student_id = :student_id")
        params["student_id"] = student_id
    if session_id:
        conditions.append("ae.session_id = :session_id")
        params["session_id"] = session_id

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    result = await db.execute(
        text(
            f"""
            SELECT ae.id, ae.device_id, ae.room_id, ae.student_id,
                   COALESCE(s.name, ae.student_id) AS student_name,
                   ae.session_id, ae.confidence, ae.camera_id, ae.created_at
            FROM attendance_events ae
            LEFT JOIN students s ON ae.student_id = s.id
            {where}
            ORDER BY ae.created_at DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    )
    return [AttendanceEventOut(**dict(r)) for r in result.mappings().all()]


@router.get("/api/v1/attendance/report")
async def download_report(
    date_from: date | None = None,
    date_to: date | None = None,
    room_id: str | None = None,
    session_id: str | None = None,
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    conditions: list[str] = []
    params: dict = {}

    if date_from:
        conditions.append("ae.created_at >= :date_from")
        params["date_from"] = datetime.combine(date_from, time.min)
    if date_to:
        conditions.append("ae.created_at < :date_to")
        params["date_to"] = datetime.combine(date_to + timedelta(days=1), time.min)
    if room_id:
        conditions.append("ae.room_id = :room_id")
        params["room_id"] = room_id
    if session_id:
        conditions.append("ae.session_id = :session_id")
        params["session_id"] = session_id

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    result = await db.execute(
        text(
            f"""
            SELECT ae.id, ae.device_id, ae.room_id, ae.student_id,
                   COALESCE(s.name, ae.student_id) AS student_name,
                   ae.session_id, ae.confidence, ae.camera_id, ae.created_at
            FROM attendance_events ae
            LEFT JOIN students s ON ae.student_id = s.id
            {where}
            ORDER BY ae.created_at
            """
        ),
        params,
    )
    rows = [dict(r) for r in result.mappings().all()]

    label = "Attendance Report"
    if date_from:
        label += f" from {date_from}"
    if date_to:
        label += f" to {date_to}"

    xlsx_bytes = generate_xlsx(rows, title=label)
    filename = f"attendance_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/v1/attendance/override")
async def list_attendance_overrides(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * per_page
    try:
        count_res = await db.execute(text("SELECT COUNT(*) FROM attendance_records WHERE is_overridden = TRUE"))
        total = count_res.scalar() or 0

        result = await db.execute(
            text(
                """
                SELECT ar.id, ar.student_id, st.name AS student_name, ar.session_id,
                       ar.status, ar.marked_via AS source, ar.override_reason AS reason,
                       ar.marked_at
                FROM attendance_records ar
                LEFT JOIN students st ON st.id = ar.student_id
                WHERE ar.is_overridden = TRUE
                ORDER BY ar.marked_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {"limit": per_page, "offset": offset},
        )
        rows = [dict(r) for r in result.mappings().all()]
        total_pages = max(1, (total + per_page - 1) // per_page)
        return {
            "items": rows,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
        }
    except Exception:
        return {"items": [], "total": 0, "page": page, "per_page": per_page, "total_pages": 1}


@router.post("/api/v1/attendance/override", response_model=AttendanceOverrideOut)
async def override_attendance(
    body: AttendanceOverrideIn,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    sess = await db.execute(
        text("SELECT id FROM sessions WHERE id = :sid"),
        {"sid": body.session_id},
    )
    if not sess.first():
        raise HTTPException(404, f"Session {body.session_id} not found")

    result = await db.execute(
        text(
            """
            INSERT INTO attendance_records (
                student_id,
                session_id,
                status,
                marked_via,
                override_reason,
                is_overridden,
                marked_at
            )
            VALUES (
                :student_id,
                CAST(:session_id AS uuid),
                :status,
                'manual',
                :reason,
                TRUE,
                NOW()
            )
            ON CONFLICT (student_id, session_id) DO UPDATE SET
                status = EXCLUDED.status,
                marked_via = 'manual',
                override_reason = EXCLUDED.override_reason,
                is_overridden = TRUE,
                marked_at = NOW()
            RETURNING id, student_id, session_id, status, marked_via AS source, marked_at
            """
        ),
        {
            "student_id": body.student_id,
            "session_id": body.session_id,
            "status": body.status,
            "reason": body.reason,
        },
    )
    row = result.mappings().first()
    await db.commit()

    try:
        sess_result = await db.execute(
            text(
                """
                SELECT ts.department, ts.year, ts.section
                FROM sessions s
                JOIN timetable_slots ts ON ts.id = s.timetable_slot_id
                WHERE s.id = :sid
                """
            ),
            {"sid": body.session_id},
        )
        ts_row = sess_result.mappings().first()
        if ts_row:
            redis = await get_redis()
            await invalidate_summary_cache(
                redis, ts_row["department"], ts_row["year"], ts_row["section"]
            )
    except Exception:
        pass

    await write_audit_log(
        db,
        current_user["id"],
        "override",
        "attendance",
        resource_id=body.session_id,
        details={"student_id": body.student_id, "status": body.status},
        request=request,
    )
    await db.commit()
    return AttendanceOverrideOut(
        id=row["id"],
        student_id=row["student_id"],
        session_id=str(row["session_id"]),
        status=row["status"],
        source=row["source"],
        marked_at=row["marked_at"],
    )
