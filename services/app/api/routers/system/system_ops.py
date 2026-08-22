import json
import os
from datetime import date, datetime, time, timedelta
from uuid import UUID

from app.core.database import async_session_factory, get_db
from app.core.runtime import get_redis
from app.core.security import get_current_user, require_role, verify_edge_api_key
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["System Ops"])

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")


def _get_master_key_hex() -> str:
    """
    Return FAISS master key in hex format.

    For production, set FAISS_MASTER_KEY (64 hex chars). For local/dev where this is
    absent, we keep process-stable fallback to avoid hard crashes.
    """
    key_hex = os.getenv("FAISS_MASTER_KEY", "")
    if key_hex:
        if len(key_hex) != 64:
            raise HTTPException(
                500, "Invalid FAISS_MASTER_KEY length; expected 64 hex chars"
            )
        try:
            bytes.fromhex(key_hex)
        except ValueError as exc:
            raise HTTPException(500, f"Invalid FAISS_MASTER_KEY hex: {exc}")
        return key_hex

    # Dev fallback only.
    generated = os.getenv("_FAISS_MASTER_KEY_FALLBACK", "")
    if not generated:
        generated = os.urandom(32).hex()
        os.environ["_FAISS_MASTER_KEY_FALLBACK"] = generated
    return generated


def _stream_file(path: str) -> StreamingResponse:
    if not os.path.exists(path):
        raise HTTPException(404, f"File not found: {os.path.basename(path)}")

    def _iter():
        with open(path, "rb") as f:
            while True:
                chunk = f.read(64 * 1024)
                if not chunk:
                    break
                yield chunk

    return StreamingResponse(_iter(), media_type="application/octet-stream")


@router.get("/api/v1/health")
async def health_detailed(current_user=Depends(require_role("superadmin", "admin"))):
    """Detailed health check — returns DB, Redis, and edge node status."""
    result = {
        "status": "ok",
        "db": "disconnected",
        "redis": "disconnected",
        "edge_nodes": [],
    }

    try:
        async with async_session_factory() as db:
            await db.execute(text("SELECT 1"))
        result["db"] = "connected"
    except Exception:
        result["status"] = "degraded"

    try:
        redis_client = await get_redis()
        await redis_client.ping()
        result["redis"] = "connected"
    except Exception:
        result["status"] = "degraded"

    try:
        async with async_session_factory() as db:
            r = await db.execute(
                text(
                    """
                    SELECT device_id, room_id, last_seen,
                           (last_seen >= NOW() - INTERVAL '5 minutes') AS online
                    FROM edge_nodes WHERE is_active = TRUE
                    """
                )
            )
            for row in r.mappings().all():
                result["edge_nodes"].append(
                    {
                        "device_id": row["device_id"],
                        "room_id": row["room_id"],
                        "online": bool(row["online"]),
                    }
                )
    except Exception:
        pass

    return result


@router.get("/health")
async def health_legacy():
    """Legacy health check — kept for backward compatibility and Docker healthcheck."""
    return {"status": "ok"}


@router.get("/api/v1/stats/attendance-rates")
async def attendance_rates(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return attendance rate percentages for today, this week, and this month."""
    today_start = datetime.combine(date.today(), time.min)
    tomorrow = datetime.combine(date.today() + timedelta(days=1), time.min)
    week_start = datetime.combine(
        date.today() - timedelta(days=date.today().weekday()), time.min
    )
    month_start = datetime.combine(date.today().replace(day=1), time.min)

    async def _rate(start, end):
        r = await db.execute(
            text(
                """
                SELECT
                    COUNT(DISTINCT fa.student_id) FILTER (
                        WHERE fa.status IN ('present', 'late', 'od_present')
                    ) AS present,
                    COUNT(DISTINCT (fa.student_id, fa.session_id)) AS total
                FROM attendance_records fa
                JOIN sessions s ON s.id = fa.session_id
                WHERE s.started_at >= :start AND s.started_at < :end
                """
            ),
            {"start": start, "end": end},
        )
        row = r.mappings().first()
        present = row["present"] or 0
        total = row["total"] or 0
        return round(100.0 * present / total, 1) if total > 0 else 0.0

    return {
        "today": await _rate(today_start, tomorrow),
        "week": await _rate(week_start, tomorrow),
        "month": await _rate(month_start, tomorrow),
    }


@router.get("/api/v1/stats")
async def stats_overview(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Quick stats for external consumers."""
    today_start = datetime.combine(date.today(), time.min)
    tomorrow = datetime.combine(date.today() + timedelta(days=1), time.min)

    r1 = await db.execute(
        text(
            "SELECT COUNT(*) FROM sessions WHERE started_at::date = :today AND ended_at IS NULL"
        ),
        {"today": date.today()},
    )
    active_sessions = r1.scalar() or 0

    r2 = await db.execute(
        text(
            "SELECT COUNT(DISTINCT student_id) FROM attendance_events WHERE created_at >= :t0 AND created_at < :t1"
        ),
        {"t0": today_start, "t1": tomorrow},
    )
    present_today = r2.scalar() or 0

    r3 = await db.execute(text("SELECT COUNT(*) FROM students WHERE is_active = TRUE"))
    total_students = r3.scalar() or 0

    r4 = await db.execute(
        text(
            "SELECT COUNT(*) FROM edge_nodes WHERE last_seen >= NOW() - INTERVAL '5 minutes'"
        )
    )
    devices_online = r4.scalar() or 0

    return {
        "active_sessions": active_sessions,
        "present_today": present_today,
        "total_students": total_students,
        "devices_online": devices_online,
    }


@router.get("/api/v1/events")
async def events_live_feed(
    limit: int = Query(default=10, le=100),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Recent attendance events (live feed)."""
    result = await db.execute(
        text(
            """
            SELECT ae.id, ae.device_id, ae.room_id, ae.student_id,
                   COALESCE(s.name, ae.student_id) AS student_name,
                   ae.session_id, ae.confidence, ae.camera_id, ae.created_at
            FROM attendance_events ae
            LEFT JOIN students s ON ae.student_id = s.id
            ORDER BY ae.created_at DESC
            LIMIT :limit
            """
        ),
        {"limit": limit},
    )
    return [dict(r) for r in result.mappings().all()]


@router.post("/api/v1/edge-nodes/{device_id}/heartbeat")
async def edge_heartbeat(
    device_id: str,
    request: Request,
    edge_key=Depends(verify_edge_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Edge node heartbeat — updates last_seen and performance metrics."""
    await db.execute(
        text(
            """
            UPDATE edge_nodes SET
                last_seen = NOW(),
                ip_address = :ip
            WHERE device_id = :did
            """
        ),
        {
            "did": device_id,
            "ip": str(request.client.host) if request.client else None,
        },
    )
    await db.commit()
    return {"status": "ok"}


@router.get("/api/v1/system/faiss/key")
async def get_faiss_decryption_key(edge_key=Depends(verify_edge_api_key)):
    """Deliver AES-256 FAISS decryption key to authenticated edge nodes."""
    return {"key": _get_master_key_hex()}


@router.get("/api/v1/system/faiss/index.enc")
async def download_faiss_index_encrypted(edge_key=Depends(verify_edge_api_key)):
    """Download encrypted FAISS index for edge sync."""
    return _stream_file(os.path.join(DATA_DIR, "faiss_index.enc"))


@router.get("/api/v1/system/faiss/student_map.enc")
async def download_student_map_encrypted(edge_key=Depends(verify_edge_api_key)):
    """Download encrypted FAISS student map for edge sync."""
    return _stream_file(os.path.join(DATA_DIR, "student_map.enc"))


@router.get("/api/v1/system/backup")
async def get_system_backup(
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Backup all core relational database tables as JSON."""
    tables = [
        "rooms",
        "users",
        "subjects",
        "students",
        "sessions",
        "attendance_records",
        "condonation_requests",
        "od_requests",
    ]
    backup_data = {}
    for table in tables:
        result = await db.execute(text(f"SELECT * FROM {table}"))
        rows = result.mappings().all()
        # Convert rows to serializable format
        serialized_rows = []
        for r in rows:
            row_dict = dict(r)
            for k, v in row_dict.items():
                if isinstance(v, (datetime, date, time)):
                    row_dict[k] = v.isoformat()
                elif isinstance(v, UUID):
                    row_dict[k] = str(v)
                elif isinstance(v, list):
                    row_dict[k] = [str(x) if isinstance(x, UUID) else x for x in v]
            serialized_rows.append(row_dict)
        backup_data[table] = serialized_rows
    
    return JSONResponse(content=backup_data)


# B-12: per-table column allowlist for restore endpoint
# Column names from the uploaded JSON are validated against this before
# being interpolated into SQL INSERT statements. Any unrecognized column
# name raises a 400 error rather than being interpolated into SQL.
RESTORE_COLUMN_ALLOWLIST: dict[str, set[str]] = {
    "rooms": {"id", "name", "building", "capacity", "room_type", "campus_id", "created_at", "updated_at"},
    "users": {"id", "username", "email", "hashed_password", "role", "department_id", "is_active", "created_at", "updated_at", "full_name"},
    "subjects": {"id", "code", "name", "credits", "department_id", "subject_type", "created_at", "updated_at"},
    "students": {"id", "name", "roll_number", "branch", "year", "section", "email", "phone", "is_active", "guardian_id", "created_at", "updated_at", "is_from_edge_event", "enrollment_status"},
    "sessions": {"id", "subject_id", "room_id", "faculty_id", "section", "start_time", "end_time", "status", "session_type", "created_at", "updated_at"},
    "attendance_records": {"id", "student_id", "session_id", "status", "marked_via", "face_confidence", "marked_at", "updated_at", "override_reason", "overridden_by"},
    "condonation_requests": {"id", "student_id", "subject_id", "session_ids", "reason", "status", "supporting_doc_path", "condonation_ground", "decided_by", "decided_at", "created_at", "updated_at"},
    "od_requests": {"id", "student_id", "subject_ids", "from_date", "to_date", "reason", "status", "supporting_doc_path", "od_type", "approved_by", "approved_at", "created_at", "updated_at"},
}


@router.get("/api/v1/system/db/table-sizes")
async def get_table_sizes(
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Per-table row/byte size stats for all tables in the public schema,
    sourced live from pg_catalog (no application table required)."""
    result = await db.execute(
        text(
            """
            SELECT
                c.relname AS table_name,
                GREATEST(c.reltuples::bigint, 0) AS row_count,
                pg_relation_size(c.oid) AS size_bytes,
                pg_indexes_size(c.oid) AS index_size_bytes,
                pg_total_relation_size(c.oid) AS total_size_bytes
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r'
            ORDER BY pg_total_relation_size(c.oid) DESC
            """
        )
    )
    return [
        {
            "table_name": r["table_name"],
            "row_count": int(r["row_count"] or 0),
            "size_kb": round(int(r["size_bytes"] or 0) / 1024, 2),
            "index_size_kb": round(int(r["index_size_bytes"] or 0) / 1024, 2),
            "total_size_kb": round(int(r["total_size_bytes"] or 0) / 1024, 2),
        }
        for r in result.mappings().all()
    ]


@router.get("/api/v1/system/archive/history")
async def get_archive_history(
    current_user=Depends(require_role("superadmin", "admin")),
):
    """List past archive operations.

    NOTE: there is no archive-job execution endpoint and no backing table
    (e.g. an `archive_log`) anywhere in the schema at head — the archival
    feature the frontend console expects was never built server-side. This
    returns an honest empty list (no archive job has ever run) instead of
    404, and instead of fabricating a bigger feature (a real archive job +
    a migration-backed history table), which is out of scope here.
    """
    return []


@router.post("/api/v1/system/restore")
async def restore_system_backup(
    file: UploadFile = File(...),
    current_user=Depends(require_role("superadmin")),
    db: AsyncSession = Depends(get_db),
):
    """Restore all core relational database tables from uploaded JSON."""
    try:
        content = await file.read()
        backup_data = json.loads(content.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON file: {exc}")

    tables = [
        "rooms",
        "users",
        "subjects",
        "students",
        "sessions",
        "attendance_records",
        "condonation_requests",
        "od_requests",
    ]

    # Truncate tables cascade style
    try:
        await db.execute(text("TRUNCATE TABLE condonation_requests, od_requests, attendance_records, sessions, students, subjects, rooms, users CASCADE;"))
        await db.commit()
    except Exception as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Database truncation failed: {exc}")

    # Restore in correct dependency order
    restored_counts = {}
    try:
        for table in tables:
            rows = backup_data.get(table, [])
            restored_counts[table] = len(rows)
            if not rows:
                continue

            columns = list(rows[0].keys())

            # B-12: Validate all column names against per-table allowlist
            allowed = RESTORE_COLUMN_ALLOWLIST.get(table, set())
            bad_cols = [c for c in columns if c not in allowed]
            if bad_cols:
                raise HTTPException(
                    status_code=400,
                    detail=f"Restore rejected: unrecognized column(s) {bad_cols!r} in table '{table}'. "
                           f"Allowed columns: {sorted(allowed)}"
                )

            col_str = ", ".join(columns)
            val_str = ", ".join(f":{c}" for c in columns)
            query = text(f"INSERT INTO {table} ({col_str}) VALUES ({val_str})")

            for r in rows:
                parsed_row = {}
                for k, v in r.items():
                    if v is None:
                        parsed_row[k] = None
                        continue
                    if isinstance(v, str):
                        # Try to parse UUID
                        try:
                            parsed_row[k] = UUID(v)
                            continue
                        except ValueError:
                            pass
                        # Try to parse ISO datetime
                        try:
                            parsed_row[k] = datetime.fromisoformat(v)
                            continue
                        except ValueError:
                            pass
                        parsed_row[k] = v
                    elif isinstance(v, list):
                        parsed_list = []
                        for item in v:
                            if isinstance(item, str):
                                try:
                                    parsed_list.append(UUID(item))
                                except ValueError:
                                    parsed_list.append(item)
                            else:
                                parsed_list.append(item)
                        parsed_row[k] = parsed_list
                    else:
                        parsed_row[k] = v
                await db.execute(query, parsed_row)
        await db.commit()
    except HTTPException:
        raise
    except Exception as exc:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Database restore failed: {exc}")

    return {
        "status": "restored",
        "counts": restored_counts
    }

