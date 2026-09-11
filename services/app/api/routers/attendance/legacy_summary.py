from datetime import date, timedelta

from app.core.database import get_db
from app.core.rate_limiter import limiter
from app.core.runtime import get_redis
from app.core.security import enforce_department_scope, require_role
from app.models.schemas import (
    AttendanceAlert,
    AttendanceAlertResponse,
    AttendanceSummaryResponse,
    StudentSummary,
    SubjectAttendance,
    SubjectInfo,
)
from app.services.attendance.summary import (
    compute_attendance_summary,
    get_attendance_alerts,
    get_cached_summary,
    set_cached_summary,
)
from app.services.enrollment.enrollment import FAISS_INDEX_PATH, STUDENT_MAP_PATH
# Deferred: importing this report module executes its module-level openpyxl
# style constants (Font/PatternFill/...), which pulls in openpyxl -- ~31 MB
# and 0.4s -- in every uvicorn worker at startup, for an endpoint most
# workers never serve. The call sites already run inside asyncio.to_thread,
# so the first import happens off the event loop too.
from app.core.lazy import lazy_callable

generate_summary_report = lazy_callable(
    "app.services.reporting.report", "generate_summary_report"
)
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Legacy Summary"])


@router.get("/api/v1/attendance/summary", response_model=AttendanceSummaryResponse)
async def attendance_summary(
    department: str | None = Query(None, description="Department code, e.g. AIML"),
    year: int | None = Query(None, ge=1, le=6, description="Academic year"),
    section: str | None = Query(None, description="Section letter, e.g. A"),
    from_date: date | None = Query(
        None, description="Start date (default: 90 days ago)"
    ),
    to_date: date | None = Query(None, description="End date (default: today)"),
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    """Subject-wise attendance percentages for a section in a date range."""
    # Only enforce department scope when a specific department is requested.
    # When called without a department (e.g. for aggregate dashboards), skip scoping.
    if department:
        await enforce_department_scope(current_user, department)

    dept_code = department or "AIML"
    year_val = year or 3
    section_code = section or "A"

    if from_date is None:
        from_date = date.today() - timedelta(days=90)
    if to_date is None:
        to_date = date.today()

    redis = await get_redis()
    cached = await get_cached_summary(
        redis, dept_code, year_val, section_code, from_date, to_date
    )
    if cached:
        data = cached
    else:
        data = await compute_attendance_summary(
            db, dept_code, year_val, section_code, from_date, to_date
        )
        await set_cached_summary(redis, data, from_date, to_date)

    return AttendanceSummaryResponse(
        department=data.department,
        year=data.year,
        section=data.section,
        from_date=date.fromisoformat(data.from_date),
        to_date=date.fromisoformat(data.to_date),
        subjects=[
            SubjectInfo(code=s.code, name=s.name, total_sessions=s.total_sessions)
            for s in data.subjects
        ],
        students=[
            StudentSummary(
                id=st.id,
                name=st.name,
                subjects={
                    code: SubjectAttendance(
                        attended=sa.attended,
                        conducted=sa.conducted,
                        percentage=sa.percentage,
                    )
                    for code, sa in st.subjects.items()
                },
                total_percentage=st.total_percentage,
            )
            for st in data.students
        ],
        section_average=data.section_average,
        below_75_count=data.below_75_count,
        below_85_count=data.below_85_count,
    )


@router.get("/api/v1/attendance/report/export")
@limiter.limit("10/minute")
async def export_summary_report(
    request: Request,
    department: str = Query(...),
    year: int = Query(..., ge=1, le=6),
    section: str = Query(...),
    from_date: date | None = Query(None),
    to_date: date | None = Query(None),
    current_user=Depends(require_role("superadmin", "admin", "faculty")),
    db: AsyncSession = Depends(get_db),
):
    """Download university-format XLSX attendance summary."""
    await enforce_department_scope(current_user, department)
    if from_date is None:
        from_date = date.today() - timedelta(days=90)
    if to_date is None:
        to_date = date.today()

    data = await compute_attendance_summary(
        db, department, year, section, from_date, to_date
    )
    xlsx_bytes = generate_summary_report(data)

    filename = f"Attendance_{year}_{department}_{section}_{from_date}_{to_date}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/v1/attendance/alerts", response_model=AttendanceAlertResponse)
async def attendance_alerts(
    department: str | None = None,
    year: int | None = Query(None, ge=1, le=6),
    section: str | None = None,
    threshold: float = Query(75.0, ge=0, le=100),
    from_date: date | None = None,
    to_date: date | None = None,
    # `viewer` is a read-only audit/accreditation role. The frontend already
    # grants it the Overview, Attendance, Summary and Analytics pages and masks
    # PII for it (see VIEWER_BLOCKED_FIELDS / useViewerPIIFilter), but this
    # endpoint refused it — so those pages rendered with every value blank and
    # a "Required role" toast. Read-only access only; the write and export
    # paths below stay closed to viewer.
    current_user=Depends(require_role("superadmin", "admin", "faculty", "viewer")),
    db: AsyncSession = Depends(get_db),
):
    """List students whose overall attendance is below the given threshold."""
    alerts_data = await get_attendance_alerts(
        db,
        threshold=threshold,
        department=department,
        year=year,
        section=section,
        from_date=from_date,
        to_date=to_date,
    )
    return AttendanceAlertResponse(
        threshold=alerts_data.threshold,
        total_alerts=alerts_data.total_alerts,
        alerts=[
            AttendanceAlert(
                student_id=a.student_id,
                student_name=a.student_name,
                department=a.department,
                year=a.year,
                section=a.section,
                overall_percentage=a.overall_percentage,
                subjects_below=a.subjects_below,
            )
            for a in alerts_data.alerts
        ],
    )


@router.get("/api/v1/faiss/index")
async def download_faiss_index(
    current_user=Depends(require_role("superadmin", "admin"))
):
    """Download faiss_index.bin for edge node synchronization."""
    path = str(FAISS_INDEX_PATH)
    import os as _os

    if not _os.path.exists(path):
        raise HTTPException(404, "FAISS index not found. Enroll students first.")

    def _iter():
        with open(path, "rb") as f:
            while chunk := f.read(64 * 1024):
                yield chunk

    return StreamingResponse(
        _iter(),
        media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment; filename=faiss_index.bin"},
    )


@router.get("/api/v1/faiss/student-map")
async def download_student_map(
    current_user=Depends(require_role("superadmin", "admin"))
):
    """Download student_map.json for edge node synchronization."""
    import json as _json

    path = STUDENT_MAP_PATH
    if not path.exists():
        raise HTTPException(404, "Student map not found. Enroll students first.")
    with open(path, encoding="utf-8") as f:
        data = _json.load(f)
    return JSONResponse(content=data)
