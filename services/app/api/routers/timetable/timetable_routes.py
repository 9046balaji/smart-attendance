from datetime import date

from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import get_current_user, require_role, write_audit_log
from app.models.schemas import (
    SyncSessionsRequest,
    SyncSessionsResponse,
    TimetableImportResponse,
    TimetableSlotOut,
    TodayScheduleResponse,
)
from app.services.timetable.timetable import (
    create_sessions_from_timetable,
    get_today_schedule,
    parse_timetable_xlsx,
    upsert_timetable_slots,
)
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Timetable"])


@router.post(
    "/api/v1/timetable/import",
    response_model=TimetableImportResponse,
    status_code=201,
)
async def import_timetable(
    request: Request,
    file: UploadFile = File(...),
    effective_from: date = Form(...),
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Upload an ACSE-style XLSX timetable and store parsed slots."""
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(422, "File must be an .xlsx spreadsheet")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(422, "Uploaded file is empty")

    from fastapi.concurrency import run_in_threadpool

    slots, warnings = await run_in_threadpool(parse_timetable_xlsx, file_bytes, effective_from)

    if not slots:
        raise HTTPException(
            422,
            detail=f"No valid timetable slots found. Warnings: {warnings}",
        )

    count = await upsert_timetable_slots(db, slots)
    sheets = {(s.department, s.year, s.section) for s in slots}

    await write_audit_log(
        db,
        current_user["id"],
        "timetable_import",
        "timetable",
        details={"sheets": len(sheets), "slots": count},
        request=request,
    )

    return TimetableImportResponse(
        status="imported",
        sheets_processed=len(sheets),
        slots_created=count,
        warnings=warnings,
    )


@router.get("/api/v1/timetable", response_model=list[TimetableSlotOut])
async def list_timetable(
    department: str | None = None,
    year: int | None = None,
    section: str | None = None,
    effective_from: date | None = None,
    current_only: bool = True,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Query timetable slots with optional filters."""
    conditions: list[str] = []
    params: dict = {}

    if current_only:
        conditions.append("ts.effective_to IS NULL")
    if department:
        conditions.append("ts.department = :dept")
        params["dept"] = department
    if year is not None:
        conditions.append("ts.year = :year")
        params["year"] = year
    if section:
        conditions.append("ts.section = :sec")
        params["sec"] = section
    if effective_from:
        conditions.append("ts.effective_from = :eff")
        params["eff"] = effective_from

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    result = await db.execute(
        text(
            f"""
            SELECT ts.id, ts.department, ts.year, ts.section,
                   ts.day_of_week, ts.period_number AS period, ts.start_time, ts.end_time,
                   ts.subject_code, ts.subject_name, ts.room_id,
                   ts.faculty_name, (ts.session_type = 'P') AS is_lab, ts.effective_from
            FROM timetable_slots ts
            {where}
            ORDER BY ts.department, ts.year, ts.section, ts.day_of_week, ts.period_number
            """
        ),
        params,
    )
    rows = result.mappings().all()
    return [
        TimetableSlotOut(
            id=r["id"],
            department=r["department"],
            year=r["year"],
            section=r["section"],
            day_of_week=r["day_of_week"],
            period=r["period"],
            start_time=str(r["start_time"])[:5],
            end_time=str(r["end_time"])[:5],
            subject_code=r["subject_code"],
            subject_name=r["subject_name"],
            room_id=r["room_id"],
            faculty_name=r["faculty_name"],
            is_lab=r["is_lab"],
            effective_from=r["effective_from"],
        )
        for r in rows
    ]


@router.get("/api/v1/timetable/today", response_model=TodayScheduleResponse)
async def timetable_today(
    department: str = Query(...),
    year: int = Query(...),
    section: str = Query(...),
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Return today's timetable schedule for a given section."""
    return await get_today_schedule(db, department, year, section)


@router.post(
    "/api/v1/timetable/sync-sessions",
    response_model=SyncSessionsResponse,
    status_code=201,
)
async def sync_sessions(
    body: SyncSessionsRequest,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Force-create sessions from timetable for a given date."""
    return await create_sessions_from_timetable(
        db, body.date, body.department, body.year, body.section
    )


# B-13: Expose the OR-Tools CP-SAT solver via a route
class SolveSubstitutionRequest(BaseModel):
    affected_slots: list[dict]
    candidate_faculty: list[dict]
    weekly_workloads: dict[str, int] = {}
    domain_overlaps: dict[str, dict] = {}


class SolveSubstitutionResponse(BaseModel):
    status: str
    assignments: dict[str, str]
    solver_used: str


@router.post(
    "/api/v1/timetable/solve",
    response_model=SolveSubstitutionResponse,
    status_code=200,
    summary="Solve faculty substitution scheduling with OR-Tools CP-SAT",
)
async def solve_timetable(
    body: SolveSubstitutionRequest,
    current_user=Depends(require_role("superadmin", "admin")),
):
    """
    B-13: Resolve faculty substitution for absent teachers using the
    Google OR-Tools CP-SAT constraint solver.

    Accepts affected slots and candidate faculty profiles, returns an
    optimal or feasible assignment mapping slot_id → faculty_id.
    Falls back to a greedy heuristic if ortools is not installed.
    """
    from app.services.timetable.solver import ORToolsTimetableSolver

    solver = ORToolsTimetableSolver()
    result = solver.solve_substitution(
        affected_slots=body.affected_slots,
        candidate_faculty=body.candidate_faculty,
        weekly_workloads=body.weekly_workloads,
        domain_overlaps=body.domain_overlaps,
    )
    return SolveSubstitutionResponse(
        status=result.get("status", "UNKNOWN"),
        assignments=result.get("assignments", {}),
        solver_used=result.get("solver_used", "cp_sat"),
    )

