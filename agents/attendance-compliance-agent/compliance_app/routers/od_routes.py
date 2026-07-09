"""On-Duty (OD) workflow endpoints."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..models import ODStatus, get_db
from ..od_workflow import (
    approve_od_faculty,
    approve_od_hod,
    create_od_request,
    get_od_request,
    get_od_requests,
    reject_od,
)

router = APIRouter(prefix="/od", tags=["OD Workflow"])


class ODCreate(BaseModel):
    student_id: str
    date: str  # YYYY-MM-DD
    reason: str
    document_url: str = None


class ODOut(BaseModel):
    id: str
    student_id: str
    date: str | None = None
    reason: str
    document_url: str | None = None
    status: str
    approved_by_faculty: str | None = None
    approved_by_hod: str | None = None
    approved_at: str | None = None

    model_config = ConfigDict(from_attributes=True)


@router.post("/", response_model=ODOut)
def create(data: ODCreate, db: Session = Depends(get_db)):
    try:
        d = date.fromisoformat(data.date)
        od = create_od_request(db, data.student_id, d, data.reason, data.document_url)
        return _od_out(od)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{request_id}/approve-faculty")
def approve_faculty(request_id: str, faculty_id: str, db: Session = Depends(get_db)):
    try:
        od = approve_od_faculty(db, request_id, faculty_id)
        return _od_out(od)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{request_id}/approve-hod")
def approve_hod(request_id: str, hod_id: str, db: Session = Depends(get_db)):
    try:
        od = approve_od_hod(db, request_id, hod_id)
        return _od_out(od)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{request_id}/reject")
def reject(
    request_id: str,
    rejected_by: str,
    reason: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        od = reject_od(db, request_id, rejected_by, reason)
        return _od_out(od)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=list[ODOut])
def list_od(
    student_id: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    st = ODStatus(status) if status else None
    ods = get_od_requests(db, student_id, st)
    return [_od_out(o) for o in ods]


@router.get("/{request_id}", response_model=ODOut)
def get(request_id: str, db: Session = Depends(get_db)):
    od = get_od_request(db, request_id)
    if not od:
        raise HTTPException(status_code=404, detail="OD request not found")
    return _od_out(od)


def _od_out(od) -> dict:
    return {
        "id": od.id,
        "student_id": od.student_id,
        "date": od.date.isoformat() if od.date else None,
        "reason": od.reason,
        "document_url": od.document_url,
        "status": od.status.value,
        "approved_by_faculty": od.approved_by_faculty,
        "approved_by_hod": od.approved_by_hod,
        "approved_at": od.approved_at.isoformat() if od.approved_at else None,
    }
