"""Condonation process endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..condonation import (
    approve_condonation,
    create_condonation_request,
    get_condonation,
    get_condonation_requests,
    pay_condonation_fee,
    reject_condonation,
)
from ..models import CondonationStatus, get_db

router = APIRouter(prefix="/condonation", tags=["Condonation"])


class CondonationCreate(BaseModel):
    student_id: str
    subject_code: str
    attendance_percent: float
    semester: str
    fee_paid: bool = False


class CondonationOut(BaseModel):
    id: str
    student_id: str
    subject_code: str
    attendance_percent: float
    semester: str
    fee_paid: bool
    status: str

    model_config = ConfigDict(from_attributes=True)


@router.post("/", response_model=CondonationOut)
def create(data: CondonationCreate, db: Session = Depends(get_db)):
    try:
        rec = create_condonation_request(
            db,
            data.student_id,
            data.subject_code,
            data.attendance_percent,
            data.semester,
            data.fee_paid,
        )
        return _rec_out(rec)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{request_id}/approve")
def approve(request_id: str, db: Session = Depends(get_db)):
    try:
        rec = approve_condonation(db, request_id)
        return _rec_out(rec)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{request_id}/reject")
def reject(request_id: str, db: Session = Depends(get_db)):
    try:
        rec = reject_condonation(db, request_id)
        return _rec_out(rec)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{request_id}/pay-fee")
def pay_fee(request_id: str, db: Session = Depends(get_db)):
    try:
        rec = pay_condonation_fee(db, request_id)
        return _rec_out(rec)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=list[CondonationOut])
def list_cond(
    student_id: str | None = None,
    subject_code: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    st = CondonationStatus(status) if status else None
    recs = get_condonation_requests(db, student_id, subject_code, st)
    return [_rec_out(r) for r in recs]


@router.get("/{request_id}", response_model=CondonationOut)
def get(request_id: str, db: Session = Depends(get_db)):
    rec = get_condonation(db, request_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Condonation request not found")
    return _rec_out(rec)


def _rec_out(rec) -> dict:
    return {
        "id": rec.id,
        "student_id": rec.student_id,
        "subject_code": rec.subject_code,
        "attendance_percent": rec.attendance_percent,
        "semester": rec.semester,
        "fee_paid": rec.fee_paid,
        "status": rec.status.value,
    }
