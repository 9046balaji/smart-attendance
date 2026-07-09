"""Subject management endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..models import Subject, get_db

router = APIRouter(prefix="/subjects", tags=["Subjects"])


class SubjectCreate(BaseModel):
    code: str
    name: str
    credits: int = 3
    branch: str = None
    semester: str = None


class SubjectOut(BaseModel):
    code: str
    name: str
    credits: int
    branch: str | None = None
    semester: str | None = None

    model_config = ConfigDict(from_attributes=True)


@router.post("/", response_model=SubjectOut)
def create_subject(data: SubjectCreate, db: Session = Depends(get_db)):
    if db.query(Subject).filter(Subject.code == data.code).first():
        raise HTTPException(status_code=400, detail="Subject code already exists")
    subj = Subject(**data.model_dump())
    db.add(subj)
    db.commit()
    db.refresh(subj)
    return subj


@router.get("/", response_model=list[SubjectOut])
def list_subjects(
    branch: str | None = None,
    semester: str | None = None,
    db: Session = Depends(get_db),
):
    q = db.query(Subject)
    if branch:
        q = q.filter(Subject.branch == branch)
    if semester:
        q = q.filter(Subject.semester == semester)
    return q.all()


@router.get("/{code}", response_model=SubjectOut)
def get_subject(code: str, db: Session = Depends(get_db)):
    s = db.query(Subject).filter(Subject.code == code).first()
    if not s:
        raise HTTPException(status_code=404, detail="Subject not found")
    return s
