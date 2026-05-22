"""Student management endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..models import Student, get_db

router = APIRouter(prefix="/students", tags=["Students"])


class StudentCreate(BaseModel):
    id: str
    name: str
    section: str
    branch: str
    semester: str
    email: str = None


class StudentOut(BaseModel):
    id: str
    name: str
    section: str
    branch: str
    semester: str
    email: str | None = None

    class Config:
        from_attributes = True


@router.post("/", response_model=StudentOut)
def create_student(data: StudentCreate, db: Session = Depends(get_db)):
    if db.query(Student).filter(Student.id == data.id).first():
        raise HTTPException(status_code=400, detail="Student ID already exists")
    student = Student(**data.model_dump())
    db.add(student)
    db.commit()
    db.refresh(student)
    return student


@router.get("/", response_model=List[StudentOut])
def list_students(section: str = None, db: Session = Depends(get_db)):
    q = db.query(Student)
    if section:
        q = q.filter(Student.section == section)
    return q.all()


@router.get("/{student_id}", response_model=StudentOut)
def get_student(student_id: str, db: Session = Depends(get_db)):
    s = db.query(Student).filter(Student.id == student_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Student not found")
    return s


@router.delete("/{student_id}")
def delete_student(student_id: str, db: Session = Depends(get_db)):
    s = db.query(Student).filter(Student.id == student_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Student not found")
    db.delete(s)
    db.commit()
    return {"detail": "Deleted"}
