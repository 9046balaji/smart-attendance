"""
Explicit SQLAlchemy Table definitions for core database tables.
Provides typed column metadata for backend services while preserving raw async execution performance.
"""

from app.models.db_metadata import metadata
from sqlalchemy import (
    BOOLEAN,
    DATE,
    DECIMAL,
    FLOAT,
    INTEGER,
    TEXT,
    TIMESTAMP,
    Column,
    ForeignKey,
    String,
    Table,
)

students_table = Table(
    "students",
    metadata,
    Column("id", TEXT, primary_key=True),
    Column("name", TEXT, nullable=False),
    Column("department", TEXT),
    Column("department_id", INTEGER, ForeignKey("departments.id")),
    Column("campus_id", INTEGER, ForeignKey("campuses.id")),
    Column("year", INTEGER),
    Column("section", TEXT),
    Column("email", TEXT),
    Column("phone", TEXT),
    Column("dob", DATE),
    Column("is_active", BOOLEAN, default=True),
    extend_existing=True,
)

users_table = Table(
    "users",
    metadata,
    Column("id", TEXT, primary_key=True),
    Column("username", TEXT, nullable=False, unique=True),
    Column("email", TEXT),
    Column("full_name", TEXT),
    Column("hashed_pwd", TEXT, nullable=False),
    Column("role", TEXT, nullable=False),
    Column("department", TEXT),
    extend_existing=True,
)

attendance_records_table = Table(
    "attendance_records",
    metadata,
    Column("id", INTEGER, primary_key=True),
    Column("session_id", INTEGER, ForeignKey("sessions.id")),
    Column("student_id", TEXT, ForeignKey("students.id")),
    Column("status", TEXT, nullable=False),
    Column("marked_via", TEXT),
    Column("confidence", FLOAT),
    Column("marked_at", TIMESTAMP),
    extend_existing=True,
)
