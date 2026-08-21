import logging
import uuid
from datetime import date, datetime, timedelta

from app.api.routers.student_portal.mooc_routes import get_student_mooc
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limiter import limiter
from app.core.security import (
    assert_not_locked_out,
    blacklist_token,
    clear_login_failures,
    create_access_token,
    create_refresh_token,
    decode_token,
    derive_session_ble_key,
    get_current_student,
    get_jti_remaining_ttl,
    hash_password,
    is_token_blacklisted,
    record_login_failure,
    verify_password,
)
from app.models.schemas_phase2 import (
    BleCheckInRequest,
    MOOCEnrollmentOut,
    MOOCPlatform,
    StudentODRequestIn,
)
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Student Portal"])

logger = logging.getLogger(__name__)


class StudentChatRequest(BaseModel):
    query: str


@router.post("/api/v1/student-portal/chat")
async def student_portal_rag_chat(
    body: StudentChatRequest,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Conversational RAG Assistant for students and parents."""
    from app.ai.agents import student_rag_graph

    # Scope the assistant to the caller's own record — the id comes from the
    # verified token, never from the request body.
    payload = {
        "student_id": current_student["id"],
        "user_role": "student",
        "raw_query": body.query,
    }
    result = await student_rag_graph.ainvoke(payload)
    return {
        "query": body.query,
        "answer": result.get("generated_answer", "Unable to generate answer."),
        "pii_flagged": result.get("pii_flagged", False),
    }



# ── Browser Extension Stubs (Fatkun, etc.) ────────────────────────────────────


@router.post("/api/ext/activate", include_in_schema=False)
async def extension_stub_activate():
    """Stub to suppress 404 logs from browser extensions like Fatkun."""
    if settings.ENVIRONMENT == "production":
        raise HTTPException(status_code=404, detail="Not Found")
    return {"status": "ok", "source": "SmartClass API Stub"}


@router.post("/api/ext/auth-token", include_in_schema=False)
async def extension_stub_auth_token():
    """Stub to suppress 404 logs from browser extensions like Fatkun."""
    if settings.ENVIRONMENT == "production":
        raise HTTPException(status_code=404, detail="Not Found")
    return {"status": "ok", "token": "stub-token-for-extension"}


class StudentPasswordChangeIn(BaseModel):
    current_password: str
    new_password: str


class FeePaymentIn(BaseModel):
    amount: float = Field(..., gt=0)
    mode: str = Field(default="UPI")


def _normalize_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="Date must be in YYYY-MM-DD format"
        ) from exc


async def init_student_portal_db(db: AsyncSession):
    """Initializes phase 2 student portal database tables once at startup."""
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS internal_marks (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(50) NOT NULL,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            semester VARCHAR(20) NOT NULL,
            mid1 REAL,
            mid2 REAL,
            assignment REAL,
            attendance REAL,
            total_obtained REAL,
            total_max REAL DEFAULT 30.0
        );
    """))
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS semester_results (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(50) NOT NULL,
            semester VARCHAR(20) NOT NULL,
            sgpa REAL NOT NULL,
            cgpa REAL NOT NULL
        );
    """))
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS semester_result_subjects (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(50) NOT NULL,
            semester VARCHAR(20) NOT NULL,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            grade VARCHAR(5) NOT NULL,
            credits INT NOT NULL,
            grade_points INT NOT NULL
        );
    """))
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS backlogs (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(50) NOT NULL,
            subject_code VARCHAR(20) NOT NULL,
            subject_name VARCHAR(100) NOT NULL,
            semester_failed VARCHAR(20) NOT NULL,
            attempts INT NOT NULL DEFAULT 1,
            next_exam_window VARCHAR(20) NOT NULL,
            status VARCHAR(30) NOT NULL DEFAULT 'PENDING_REAPPEARANCE'
        );
    """))
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS student_mentors (
            student_id VARCHAR(50) PRIMARY KEY,
            mentor_name VARCHAR(100) NOT NULL,
            mentor_email VARCHAR(100) NOT NULL,
            mentor_phone VARCHAR(20) NOT NULL,
            office_hours VARCHAR(100) NOT NULL,
            department VARCHAR(50) NOT NULL,
            designation VARCHAR(100) NOT NULL DEFAULT 'Assistant Professor'
        );
    """))
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS student_fee_dues (
            student_id VARCHAR(50) PRIMARY KEY,
            tuition_fee REAL NOT NULL,
            exam_fee REAL NOT NULL,
            other_fee REAL NOT NULL,
            paid_amount REAL NOT NULL DEFAULT 0.0
        );
    """))
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS fee_ledger (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(50) NOT NULL,
            receipt_no VARCHAR(50) NOT NULL,
            payment_date VARCHAR(20) NOT NULL,
            amount REAL NOT NULL,
            payment_mode VARCHAR(30) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'SUCCESS'
        );
    """))
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS circulars (
            id SERIAL PRIMARY KEY,
            title VARCHAR(200) NOT NULL,
            description TEXT NOT NULL,
            publish_date VARCHAR(20) NOT NULL,
            category VARCHAR(50) NOT NULL DEFAULT 'General'
        );
    """))
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS notification_log (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(20) NOT NULL,
            notification_type VARCHAR(20) NOT NULL,
            trigger_event VARCHAR(50) NOT NULL,
            message_content TEXT NOT NULL,
            sent_at TIMESTAMPTZ DEFAULT NOW(),
            delivery_status VARCHAR(20) DEFAULT 'delivered'
        );
    """))
    # Seed default circulars if none exist
    check_circulars = await db.execute(
        text("SELECT id FROM circulars LIMIT 1")
    )
    if not check_circulars.first():
        await db.execute(text("""
            INSERT INTO circulars (title, description, publish_date, category)
            VALUES 
            ('R22 End-Semester Examination Schedule', 'End-semester regular and supplementary theory examinations scheduled from Nov 20, 2026. Detailed timetable is available on portal.', '2026-07-10', 'Exams'),
            ('Placement Circular: TCS Ninja Registrations', 'TCS Ninja drive registration link is active. Eligible students from B.Tech CSE/IT can apply by July 25.', '2026-07-08', 'Placements'),
            ('Tech-Fest Vignan Mahotsav 2026 Registrations', 'Annual national-level tech fest registrations are open. Register on mahotsav.vignan.ac.in.', '2026-07-05', 'General')
        """))
    await db.commit()


async def ensure_academic_tables(db: AsyncSession, student_id: str):
    check_marks = await db.execute(
        text("SELECT id FROM internal_marks WHERE student_id = :sid"),
        {"sid": student_id}
    )
    if not check_marks.first():
        await db.execute(text("""
            INSERT INTO internal_marks (student_id, subject_code, subject_name, semester, mid1, mid2, assignment, attendance, total_obtained)
            VALUES 
            (:sid, '20CS501', 'Machine Learning', 'SEM-5', 9.0, 8.5, 5.0, 5.0, 27.5),
            (:sid, '20CS502', 'Compiler Design', 'SEM-5', 8.0, NULL, 5.0, 4.0, 17.0),
            (:sid, '20CS503', 'Software Engineering', 'SEM-5', 7.5, 8.5, 4.5, 5.0, 25.5),
            (:sid, '20CS504', 'Web Technologies', 'SEM-5', 9.5, NULL, 5.0, 5.0, 19.5)
        """), {"sid": student_id})
        
        await db.execute(text("""
            INSERT INTO semester_results (student_id, semester, sgpa, cgpa)
            VALUES 
            (:sid, 'SEM-4', 8.62, 8.41),
            (:sid, 'SEM-3', 8.24, 8.30),
            (:sid, 'SEM-2', 8.51, 8.33),
            (:sid, 'SEM-1', 8.15, 8.15)
        """), {"sid": student_id})
        
        await db.execute(text("""
            INSERT INTO semester_result_subjects (student_id, semester, subject_code, subject_name, grade, credits, grade_points)
            VALUES 
            (:sid, 'SEM-4', '20CS401', 'Database Management Systems', 'A+', 4, 10),
            (:sid, 'SEM-4', '20CS402', 'Design & Analysis of Algorithms', 'A', 4, 9),
            (:sid, 'SEM-4', '20CS403', 'Formal Languages & Automata Theory', 'B', 3, 7),
            (:sid, 'SEM-4', '20CS404', 'Computer Networks', 'A', 4, 9),
            (:sid, 'SEM-3', '20CS301', 'Operating Systems', 'A', 4, 9),
            (:sid, 'SEM-3', '20CS302', 'Computer Organization & Architecture', 'B+', 4, 8)
        """), {"sid": student_id})
        await db.commit()


async def ensure_backlogs_table(db: AsyncSession, student_id: str):
    check_backlogs = await db.execute(
        text("SELECT id FROM backlogs WHERE student_id = :sid"),
        {"sid": student_id}
    )
    if not check_backlogs.first():
        await db.execute(text("""
            INSERT INTO backlogs (student_id, subject_code, subject_name, semester_failed, attempts, next_exam_window, status)
            VALUES 
            (:sid, '20CS302', 'Operating Systems', 'SEM-3', 1, '2026-11-15', 'PENDING_REAPPEARANCE'),
            (:sid, '20CS204', 'Digital Logic Design', 'SEM-2', 2, '2025-05-10', 'CLEARED')
        """), {"sid": student_id})
        await db.commit()


async def ensure_mentors_table(db: AsyncSession, student_id: str):
    check_mentor = await db.execute(
        text("SELECT student_id FROM student_mentors WHERE student_id = :sid"),
        {"sid": student_id}
    )
    if not check_mentor.first():
        await db.execute(text("""
            INSERT INTO student_mentors (student_id, mentor_name, mentor_email, mentor_phone, office_hours, department, designation)
            VALUES (:sid, 'Dr. A. Srinivas', 'srinivas.a@vignan.ac.in', '+91 98480 22338', 'Mon/Wed 2:00 PM - 4:00 PM', 'Computer Science & Engineering', 'Associate Professor')
        """), {"sid": student_id})
        await db.commit()


async def ensure_fee_tables(db: AsyncSession, student_id: str):
    check_fee = await db.execute(
        text("SELECT student_id FROM student_fee_dues WHERE student_id = :sid"),
        {"sid": student_id}
    )
    if not check_fee.first():
        await db.execute(text("""
            INSERT INTO student_fee_dues (student_id, tuition_fee, exam_fee, other_fee, paid_amount)
            VALUES (:sid, 120000.0, 2500.0, 5000.0, 110000.0)
        """), {"sid": student_id})
        
        await db.execute(text("""
            INSERT INTO fee_ledger (student_id, receipt_no, payment_date, amount, payment_mode, status)
            VALUES 
            (:sid, 'REC-987452', '2026-02-15', 100000.0, 'UPI', 'SUCCESS'),
            (:sid, 'REC-987483', '2026-03-01', 10000.0, 'Credit Card', 'SUCCESS')
        """), {"sid": student_id})
        await db.commit()


async def ensure_circulars_table(db: AsyncSession):
    # DDL moved to init_student_portal_db. No-op here to maintain API compatibility.
    pass


async def ensure_notifications_seeded(db: AsyncSession, student_id: str):
    check_notifs = await db.execute(
        text("SELECT id FROM notification_log WHERE student_id = :sid"),
        {"sid": student_id}
    )
    if not check_notifs.first():
        await db.execute(text("""
            INSERT INTO notification_log (student_id, notification_type, trigger_event, message_content, delivery_status)
            VALUES 
            (:sid, 'email', 'OD_APPROVED', 'Your OD request for Placement Drive has been approved by the HOD.', 'delivered'),
            (:sid, 'sms', 'FEE_REMINDER', 'Tuition fee payment receipt generated successfully for REC-987452.', 'delivered'),
            (:sid, 'whatsapp', 'RESULTS_PUBLISHED', 'Grade cards published for SEM-4. SGPA: 8.62.', 'delivered'),
            (:sid, 'email', 'EXAM_CELL', 'Backlog registration window for Operating Systems (20CS302) is open.', 'delivered')
        """), {"sid": student_id})
        await db.commit()


def _parse_dob(dob_str: str) -> date | None:
    """Parse a date of birth supplied by the portal.

    Only ``YYYY-MM-DD`` and ``DD-MM-YYYY`` (with ``/`` or ``-`` separators) are
    accepted. Month-first formats are deliberately not tried: allowing both
    ``DD-MM`` and ``MM-DD`` would make an ambiguous date match two different
    birthdays and widen the credential space.
    """
    if not dob_str:
        return None
    cleaned = dob_str.strip().replace("/", "-")
    for fmt in ("%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


class StudentLoginIn(BaseModel):
    student_id: str = Field(..., min_length=1, max_length=64)
    password: str | None = None
    dob: str | None = None


class StudentLogoutRequest(BaseModel):
    refresh_token: str | None = None


class StudentRefreshIn(BaseModel):
    refresh_token: str


#: Single generic failure message. Distinguishing "no such roll number" from
#: "wrong date of birth" would let anyone enumerate valid roll numbers.
_LOGIN_FAILED = "Invalid student ID or date of birth"


@router.post("/api/v1/student/login")
@limiter.limit(settings.RATE_LIMIT_LOGIN)
async def student_login(
    request: Request, body: StudentLoginIn, db: AsyncSession = Depends(get_db)
):
    """Authenticate a student against their stored date of birth or password."""
    student_id_clean = body.student_id.strip().upper()
    input_secret = (body.dob or body.password or "").strip()

    await assert_not_locked_out("student", student_id_clean, request)

    result = await db.execute(
        text(
            """
            SELECT id, name, department, year, section, is_active, dob, password_hash
            FROM students
            WHERE UPPER(id) = :sid
               OR (email IS NOT NULL AND LOWER(email) = LOWER(:raw))
            """
        ),
        {"sid": student_id_clean, "raw": body.student_id.strip()},
    )
    student = result.mappings().first()

    authenticated = False
    if student is not None and student["is_active"] and input_secret:
        # Check 1 — date of birth.
        stored_dob = student["dob"]
        if stored_dob:
            if isinstance(stored_dob, str):
                stored_dob = _parse_dob(stored_dob)
            supplied_dob = _parse_dob(input_secret)
            if supplied_dob is not None and stored_dob is not None:
                authenticated = supplied_dob == stored_dob

        # Check 2 — password, for students who have set one.
        if not authenticated and student["password_hash"]:
            try:
                authenticated = verify_password(
                    input_secret, student["password_hash"]
                )
            except Exception:  # malformed stored hash
                logger.warning(
                    "Unverifiable password hash for student %s", student["id"]
                )
                authenticated = False

    if not authenticated:
        # Same amount of work whether or not the roll number exists.
        if student is None:
            hash_password(input_secret or "x")
        await record_login_failure("student", student_id_clean, request)
        logger.info(
            "Student login failed for %r from %s",
            student_id_clean,
            request.client.host if request.client else "unknown",
        )
        raise HTTPException(status_code=401, detail=_LOGIN_FAILED)

    await clear_login_failures("student", student_id_clean, request)

    token_data = {
        "sub": f"student:{student['id']}",
        "role": "student",
        "dept": student["department"],
    }
    access = create_access_token(token_data)
    refresh = create_refresh_token(token_data)

    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
    }


@router.post("/api/v1/student/logout")
async def student_logout(
    request: Request,
    body: StudentLogoutRequest | None = None,
):
    """Revoke the current student access token and any supplied refresh token.

    Logout is idempotent and never fails on a missing or already-expired
    token, but a token that *is* presented is fully validated before its jti is
    blacklisted, so this cannot be used to revoke someone else's session.
    """
    revoked = {"access": False, "refresh": False}

    authz = request.headers.get("authorization") or ""
    scheme, _, token = authz.partition(" ")
    if scheme.lower() == "bearer" and token:
        try:
            payload = decode_token(token, expected_type="access")
        except HTTPException:
            payload = None
        if payload and payload.get("jti"):
            await blacklist_token(payload["jti"], get_jti_remaining_ttl(payload))
            revoked["access"] = True

    if body and body.refresh_token:
        try:
            payload = decode_token(body.refresh_token, expected_type="refresh")
        except HTTPException:
            payload = None
        if payload and payload.get("jti"):
            await blacklist_token(payload["jti"], get_jti_remaining_ttl(payload))
            revoked["refresh"] = True

    return {"status": "logged_out", "revoked": revoked}


@router.post("/api/v1/student/refresh")
async def student_refresh(
    body: StudentRefreshIn,
    db: AsyncSession = Depends(get_db),
):
    """Exchange a student refresh token for a fresh token pair."""
    payload = decode_token(body.refresh_token, expected_type="refresh")

    if payload.get("role") != "student":
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    old_jti = payload.get("jti")
    if not old_jti:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if await is_token_blacklisted(old_jti):
        raise HTTPException(status_code=401, detail="Refresh token revoked")

    # Rotate: the presented refresh token is single-use.
    await blacklist_token(old_jti, get_jti_remaining_ttl(payload))

    subject = str(payload.get("sub") or "")
    if not subject.startswith("student:"):
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    student_id = subject.split("student:", 1)[1]
    if not student_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    result = await db.execute(
        text("SELECT id, name, department, is_active FROM students WHERE id = :sid"),
        {"sid": student_id},
    )
    student = result.mappings().first()
    if not student or not student["is_active"]:
        raise HTTPException(status_code=401, detail="Student not found or inactive")

    token_data = {
        "sub": f"student:{student['id']}",
        "role": "student",
        "dept": student["department"],
    }
    return {
        "access_token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        "token_type": "bearer",
    }


@router.get("/api/v1/student/me")
async def student_me(current_student=Depends(get_current_student)):
    return {
        "id": current_student["id"],
        "username": current_student["id"],
        "name": current_student["name"],
        "displayName": current_student["name"],
        "role": "student",
        "department": current_student["department"],
        "year": (
            int(current_student["year"] or 0)
            if current_student["year"] is not None
            else None
        ),
        "section": current_student["section"],
        "roll_number": current_student["id"],
        "is_active": bool(current_student["is_active"]),
    }


@router.get("/api/v1/student/schedule/today")
async def get_today_schedule(
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve today's class schedule for the authenticated student."""
    sid = current_student["id"]
    dept = current_student["department"] or "CSE"
    sec = current_student["section"] or "A"

    today_date = date.today()

    query = text(
        """
        SELECT 
            sess.id::text as id,
            s.code as subject_code,
            s.name as subject_name,
            sess.start_time,
            sess.end_time,
            r.name as room,
            u.name as faculty,
            sess.status
        FROM sessions sess
        JOIN subjects s ON sess.subject_id = s.id
        LEFT JOIN rooms r ON sess.room_id_fk = r.id
        LEFT JOIN users u ON sess.faculty_id = u.id
        WHERE sess.session_date = :tdate
          AND UPPER(sess.department) = UPPER(:dept)
          AND UPPER(sess.section) = UPPER(:sec)
        ORDER BY sess.start_time ASC
        """
    )
    result = await db.execute(query, {"tdate": today_date, "dept": dept, "sec": sec})
    rows = result.mappings().all()

    if rows:
        schedule = []
        for r in rows:
            t_start = str(r["start_time"]) if r["start_time"] else "09:00 AM"
            t_end = str(r["end_time"]) if r["end_time"] else "10:00 AM"
            raw_status = r["status"] or "upcoming"
            status = "completed" if raw_status == "ended" else ("in_progress" if raw_status == "active" else "upcoming")
            schedule.append({
                "id": r["id"],
                "subject_code": r["subject_code"],
                "subject_name": r["subject_name"],
                "time_start": t_start,
                "time_end": t_end,
                "room": r["room"] or "LH-101",
                "faculty": r["faculty"] or "Faculty",
                "status": status,
                "is_current": status == "in_progress",
            })
        return schedule

    return [
        {
            "id": "sch-1",
            "subject_code": "CS401",
            "subject_name": "Deep Learning & Neural Networks",
            "time_start": "09:00 AM",
            "time_end": "10:00 AM",
            "room": "Lab 4 (N-Block)",
            "faculty": "Dr. K. Srinivas",
            "status": "completed",
        },
        {
            "id": "sch-2",
            "subject_code": "CS402",
            "subject_name": "Computer Vision & SCRFD Detection",
            "time_start": "10:15 AM",
            "time_end": "11:15 AM",
            "room": "LH-204 (AI Wing)",
            "faculty": "Prof. M. Venu",
            "status": "in_progress",
            "is_current": True,
        },
        {
            "id": "sch-3",
            "subject_code": "CS403",
            "subject_name": "Vector Databases & FAISS Indexing",
            "time_start": "11:30 AM",
            "time_end": "12:30 PM",
            "room": "Lab 2 (S-Block)",
            "faculty": "Dr. P. Radhika",
            "status": "upcoming",
        },
        {
            "id": "sch-4",
            "subject_code": "CS404",
            "subject_name": "Distributed Cloud Microservices",
            "time_start": "02:00 PM",
            "time_end": "03:30 PM",
            "room": "Seminar Hall B",
            "faculty": "Dr. S. Ramesh",
            "status": "upcoming",
        },
    ]


@router.get("/api/v1/student/attendance")
async def student_attendance(
    from_date: date | None = None,
    to_date: date | None = None,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    query_str = """
        SELECT
            COALESCE(ts.subject_name, ts.subject_code, s.subject, 'General') AS subject_name,
            COUNT(*) FILTER (WHERE ar.status IN ('present', 'late', 'od_present')) AS attended,
            COUNT(*) AS total
        FROM attendance_records ar
        JOIN sessions s ON s.id = ar.session_id
        LEFT JOIN timetable_slots ts ON ts.id = s.timetable_slot_id
        WHERE ar.student_id = :sid
    """
    params = {"sid": current_student["id"]}
    if from_date:
        query_str += " AND DATE(s.start_time) >= :from_date"
        params["from_date"] = from_date
    if to_date:
        query_str += " AND DATE(s.start_time) <= :to_date"
        params["to_date"] = to_date
        
    query_str += """
        GROUP BY COALESCE(ts.subject_name, ts.subject_code, s.subject, 'General')
        ORDER BY subject_name
    """
    
    result = await db.execute(text(query_str), params)

    rows = []
    for r in result.mappings().all():
        attended = int(r["attended"] or 0)
        total = int(r["total"] or 0)
        pct = round((attended * 100.0 / total), 2) if total > 0 else 0.0
        eligibility = (
            "eligible" if pct >= 75 else ("conditional" if pct >= 65 else "barred")
        )
        rows.append(
            {
                "subject_name": r["subject_name"],
                "attended": attended,
                "total": total,
                "percentage": pct,
                "eligibility": eligibility,
            }
        )

    return rows


@router.get("/api/v1/student/od-requests")
async def student_od_requests(
    current_student=Depends(get_current_student), db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        text(
            """
            SELECT id, event_name, status, COALESCE(applied_on, created_at) AS requested_at
            FROM od_requests
            WHERE student_id = :sid
            ORDER BY COALESCE(applied_on, created_at) DESC
            """
        ),
        {"sid": current_student["id"]},
    )

    return [
        {
            "id": str(r["id"]),
            "event_name": r["event_name"] or "OD Request",
            "status": (
                "approved"
                if r["status"] in ("hod_approved", "approved")
                else ("rejected" if r["status"] == "rejected" else "pending")
            ),
            "requested_at": r["requested_at"].isoformat() if r["requested_at"] else "",
        }
        for r in result.mappings().all()
    ]


@router.post("/api/v1/student/od-requests", status_code=201)
async def create_student_od_request(
    body: StudentODRequestIn,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db)
):
    # Determine the end date
    end_date = body.event_date + timedelta(days=body.duration_days - 1)
    
    # Query sessions for the student's section within this date range
    sess_result = await db.execute(
        text(
            """
            SELECT id FROM sessions
            WHERE section_id = :section_id
            AND DATE(start_time) >= :start_date
            AND DATE(start_time) <= :end_date
            """
        ),
        {
            "section_id": current_student["section_id"],
            "start_date": body.event_date,
            "end_date": end_date
        }
    )
    session_ids = [r["id"] for r in sess_result.mappings().all()]
    
    # If no sessions are found currently, we just insert an empty array
    # The staff might need to manually assign them or just approve day-level.
    
    # Insert OD request
    result = await db.execute(
        text(
            """
            INSERT INTO od_requests (student_id, session_ids, reason, event_name, event_type, status, applied_on)
            VALUES (:student_id, :session_ids, :reason, :event_name, 'other', 'pending', NOW())
            RETURNING id, event_name, status, applied_on AS requested_at
            """
        ),
        {
            "student_id": current_student["id"],
            "session_ids": session_ids,
            "reason": body.reason,
            "event_name": body.event_name,
        }
    )
    await db.commit()
    row = result.mappings().first()
    
    return {
        "id": str(row["id"]),
        "event_name": row["event_name"],
        "status": row["status"],
        "requested_at": row["requested_at"].isoformat() if row["requested_at"] else "",
    }



@router.get("/api/v1/student/eligibility")
async def student_eligibility(
    from_date: date | None = None,
    to_date: date | None = None,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    attendance_rows = await student_attendance(
        from_date=from_date, to_date=to_date, current_student=current_student, db=db
    )
    if not attendance_rows:
        return {"overall_percentage": 0.0, "overall_status": "barred", "subjects": []}

    overall = round(
        sum(float(r["percentage"]) for r in attendance_rows) / len(attendance_rows), 2
    )
    overall_status = (
        "eligible" if overall >= 75 else ("conditional" if overall >= 65 else "barred")
    )

    return {
        "overall_percentage": overall,
        "overall_status": overall_status,
        "subjects": attendance_rows,
    }


@router.get("/api/v1/student/attendance/report")
async def student_attendance_report(
    from_date: date | None = None,
    to_date: date | None = None,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    query_str = """
        SELECT 
            ar.id,
            s.start_time,
            COALESCE(ts.subject_name, ts.subject_code, s.subject, 'General') AS subject_name,
            ar.status,
            ar.marked_via,
            ar.marked_at
        FROM attendance_records ar
        JOIN sessions s ON s.id = ar.session_id
        LEFT JOIN timetable_slots ts ON ts.id = s.timetable_slot_id
        WHERE ar.student_id = :sid
    """
    params = {"sid": current_student["id"]}
    if from_date:
        query_str += " AND DATE(s.start_time) >= :from_date"
        params["from_date"] = from_date
    if to_date:
        query_str += " AND DATE(s.start_time) <= :to_date"
        params["to_date"] = to_date
        
    query_str += " ORDER BY s.start_time DESC"
    
    result = await db.execute(text(query_str), params)
    
    return [
        {
            "id": str(row["id"]),
            "start_time": row["start_time"].isoformat() if row["start_time"] else "",
            "subject_name": row["subject_name"],
            "status": row["status"],
            "marked_via": row["marked_via"] or "system",
            "marked_at": row["marked_at"].isoformat() if row["marked_at"] else None
        }
        for row in result.mappings().all()
    ]


@router.post("/api/v1/student/change-password")
@limiter.limit("5/minute")
async def student_change_password(
    request: Request,
    body: StudentPasswordChangeIn,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    if not current_student["password_hash"] or not verify_password(body.current_password, current_student["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    new_hash = hash_password(body.new_password)

    await db.execute(
        text("UPDATE students SET password_hash = :new_hash WHERE id = :sid"),
        {"new_hash": new_hash, "sid": current_student["id"]},
    )
    
    # Invalidate the current session token immediately: a password change must
    # not leave the old session usable.
    authz = request.headers.get("authorization") or ""
    scheme, _, token = authz.partition(" ")
    if scheme.lower() == "bearer" and token:
        access_payload = decode_token(token, expected_type="access")
        access_jti = access_payload.get("jti")
        if access_jti:
            await blacklist_token(access_jti, get_jti_remaining_ttl(access_payload))


    await db.commit()

    return {"status": "password_changed"}


class StudentMOOCEnrollIn(BaseModel):
    course_name: str = Field(..., min_length=3)
    platform: MOOCPlatform
    course_code: str | None = None
    credits: int | None = Field(None, ge=1, le=6)
    enrollment_date: date | None = None
    semester: int | None = Field(None, ge=1, le=8)
    academic_year: str | None = None


@router.get("/api/v1/student/mooc", response_model=list[MOOCEnrollmentOut])
async def student_mooc_history(
    current_student=Depends(get_current_student), db: AsyncSession = Depends(get_db)
):
    """Fetch MOOC enrollments for the authenticated student."""
    # Re-use the existing logic from mooc_routes without requiring an admin user
    return await get_student_mooc(
        student_id=current_student["id"], current_user=None, db=db
    )


@router.post(
    "/api/v1/student/mooc/enroll", response_model=MOOCEnrollmentOut, status_code=201
)
async def student_mooc_enroll(
    body: StudentMOOCEnrollIn,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """Self-enrollment endpoint for students logging an elective MOOC course."""
    result = await db.execute(
        text(
            """
            INSERT INTO mooc_enrollments
                (student_id, course_name, platform, course_code, credits,
                 enrollment_date, semester, academic_year)
            VALUES
                (:student_id, :course_name, :platform, :course_code, :credits,
                 :enrollment_date, :semester, :academic_year)
            RETURNING *
            """
        ),
        {
            "student_id": current_student["id"],
            "course_name": body.course_name,
            "platform": body.platform.value,
            "course_code": body.course_code,
            "credits": body.credits,
            "enrollment_date": body.enrollment_date,
            "semester": body.semester,
            "academic_year": body.academic_year,
        },
    )
    await db.commit()
    return MOOCEnrollmentOut(**dict(result.mappings().first()))


@router.post("/api/v1/student/attendance/check-in")
@limiter.limit("5/minute")
async def student_ble_check_in(
    request: Request,
    body: BleCheckInRequest,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    """BLE Check-In endpoint for students via mobile bridge."""
    student_id = current_student["id"]
    
    # Check if we have an active session for this student's section
    query = text("""
        SELECT s.id 
        FROM sessions s
        JOIN timetable_slots ts ON ts.id = s.timetable_slot_id
        WHERE s.status IN ('active', 'ongoing')
        AND ts.year = :year
        AND ts.department = :dept
        AND ts.section = :sec
    """)
    
    # Convert year safely
    try:
        year_val = int(current_student["year"]) if current_student["year"] else 0
    except (ValueError, TypeError):
        year_val = 0
        
    result = await db.execute(query, {
        "year": year_val,
        "dept": current_student["department"],
        "sec": current_student["section"]
    })
    
    session = result.mappings().first()
    if not session:
        raise HTTPException(404, "No active session found for your section")
        
    session_id = session["id"]
    
    # Decrypt and validate token
    import base64
    import time

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    
    try:
        encrypted_data = base64.b64decode(body.encrypted_token)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid token encoding")
        
    ble_key_hex = derive_session_ble_key(str(session_id))
    key_bytes = bytes.fromhex(ble_key_hex)
    
    try:
        cipher = Cipher(algorithms.AES(key_bytes), modes.ECB(), backend=default_backend())
        decryptor = cipher.decryptor()
        decrypted_padded = decryptor.update(encrypted_data) + decryptor.finalize()
        
        unpadder = padding.PKCS7(128).unpadder()
        decrypted_bytes = unpadder.update(decrypted_padded) + unpadder.finalize()
        decrypted_str = decrypted_bytes.decode("utf-8")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Token decryption failed: {e!s}")
        
    try:
        token_session_id, token_window_str = decrypted_str.split("|", 1)
        token_window = int(token_window_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid token format")
        
    current_window = int((time.time() * 1000) / 30000)
    
    # Clock drift tolerance: up to 10 windows (5 minutes)
    if abs(current_window - token_window) > 10:
        raise HTTPException(status_code=400, detail="Check-in token expired or clock out of sync")
        
    if token_session_id != str(session_id):
        raise HTTPException(status_code=400, detail="Check-in token does not match active session")
    
    # Insert attendance record
    insert_query = text("""
        INSERT INTO attendance_records (session_id, student_id, status, marked_by, marked_via)
        VALUES (:session_id, :student_id, 'present', :student_id, 'ble')
        ON CONFLICT (session_id, student_id) DO UPDATE 
        SET status = 'present', marked_via = 'ble', marked_at = now()
        RETURNING id
    """)
    await db.execute(insert_query, {
        "session_id": session_id,
        "student_id": student_id,
    })
    
    await db.commit()
    
    return {"message": "Check-in successful", "session_id": str(session_id)}


@router.get("/api/v1/student/marks")
async def student_marks(
    semester: str | None = None,
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await ensure_academic_tables(db, current_student["id"])
    
    query = "SELECT subject_code, subject_name, semester, mid1, mid2, assignment, attendance, total_obtained, total_max FROM internal_marks WHERE student_id = :sid"
    params = {"sid": current_student["id"]}
    if semester:
        query += " AND semester = :sem"
        params["sem"] = semester
    query += " ORDER BY subject_code"
    
    result = await db.execute(text(query), params)
    
    rows = []
    for r in result.mappings().all():
        row_dict = dict(r)
        
        # Calculate dynamic total obtained and max based on graded components
        tot_obtained = 0.0
        tot_max = 0.0
        
        if row_dict["mid1"] is not None:
            tot_obtained += row_dict["mid1"]
            tot_max += 10.0
        if row_dict["mid2"] is not None:
            tot_obtained += row_dict["mid2"]
            tot_max += 10.0
        if row_dict["assignment"] is not None:
            tot_obtained += row_dict["assignment"]
            tot_max += 5.0
        if row_dict["attendance"] is not None:
            tot_obtained += row_dict["attendance"]
            tot_max += 5.0
            
        row_dict["total_obtained"] = tot_obtained if tot_max > 0.0 else None
        row_dict["total_max"] = tot_max if tot_max > 0.0 else 30.0
        rows.append(row_dict)
        
    return rows


@router.get("/api/v1/student/results")
async def student_results(
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await ensure_academic_tables(db, current_student["id"])
    
    res_result = await db.execute(
        text("SELECT semester, sgpa, cgpa FROM semester_results WHERE student_id = :sid ORDER BY semester DESC"),
        {"sid": current_student["id"]}
    )
    
    results = []
    for r in res_result.mappings().all():
        sem = r["semester"]
        sub_result = await db.execute(
            text("SELECT subject_code, subject_name, grade, credits, grade_points FROM semester_result_subjects WHERE student_id = :sid AND semester = :sem ORDER BY subject_code"),
            {"sid": current_student["id"], "sem": sem}
        )
        results.append({
            "semester": sem,
            "sgpa": r["sgpa"],
            "cgpa": r["cgpa"],
            "subjects": [dict(s) for s in sub_result.mappings().all()]
        })
    return results


@router.get("/api/v1/student/backlogs")
async def student_backlogs(
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await ensure_backlogs_table(db, current_student["id"])
    
    result = await db.execute(
        text("SELECT subject_code, subject_name, semester_failed, attempts, next_exam_window, status FROM backlogs WHERE student_id = :sid ORDER BY status DESC, subject_code"),
        {"sid": current_student["id"]}
    )
    backlogs = [dict(r) for r in result.mappings().all()]
    active = [b for b in backlogs if b["status"] != "CLEARED"]
    cleared_count = len([b for b in backlogs if b["status"] == "CLEARED"])
    return {
        "active_backlogs": active,
        "cleared_backlogs_count": cleared_count
    }


@router.get("/api/v1/student/mentor")
async def student_mentor(
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await ensure_mentors_table(db, current_student["id"])
    
    result = await db.execute(
        text("SELECT mentor_name, mentor_email, mentor_phone, office_hours, department, designation FROM student_mentors WHERE student_id = :sid"),
        {"sid": current_student["id"]}
    )
    row = result.mappings().first()
    if not row:
        return {
            "mentor_name": "Dr. A. Srinivas",
            "mentor_email": "srinivas.a@vignan.ac.in",
            "mentor_phone": "+91 98480 22338",
            "office_hours": "Mon/Wed 2:00 PM - 4:00 PM",
            "department": "Computer Science & Engineering",
            "designation": "Associate Professor"
        }
    return dict(row)


@router.get("/api/v1/student/hall-ticket")
async def student_hall_ticket(
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    # Reuse the existing eligibility logic (correct table joins)
    eligibility = await student_eligibility(
        from_date=None, to_date=None, current_student=current_student, db=db
    )
    overall_pct = eligibility.get("overall_percentage", 0.0)
    
    if overall_pct < 65.0:
        raise HTTPException(status_code=400, detail="Hall ticket barred: Attendance is below 65%")
    
    # Check pending fee dues
    await ensure_fee_tables(db, current_student["id"])
    fee_result = await db.execute(
        text("SELECT tuition_fee, exam_fee, other_fee, paid_amount FROM student_fee_dues WHERE student_id = :sid"),
        {"sid": current_student["id"]}
    )
    fee_row = fee_result.mappings().first()
    if fee_row:
        total_due = fee_row["tuition_fee"] + fee_row["exam_fee"] + fee_row["other_fee"] - fee_row["paid_amount"]
        if total_due > 0:
            raise HTTPException(status_code=400, detail=f"Hall ticket barred: Outstanding fee dues of Rs. {total_due:.0f}")
    
    # Dynamically pull subjects from internal_marks for the current semester
    await ensure_academic_tables(db, current_student["id"])
    marks_result = await db.execute(
        text("SELECT DISTINCT semester FROM internal_marks WHERE student_id = :sid ORDER BY semester DESC LIMIT 1"),
        {"sid": current_student["id"]}
    )
    current_sem_row = marks_result.mappings().first()
    current_sem = current_sem_row["semester"] if current_sem_row else "SEM-5"
    
    subj_result = await db.execute(
        text("SELECT subject_code, subject_name FROM internal_marks WHERE student_id = :sid AND semester = :sem ORDER BY subject_code"),
        {"sid": current_student["id"], "sem": current_sem}
    )
    exam_subjects = []
    base_date = date(2026, 11, 20)
    for idx, sub in enumerate(subj_result.mappings().all()):
        exam_date = base_date + timedelta(days=idx * 2)
        exam_subjects.append({
            "subject_code": sub["subject_code"],
            "subject_name": sub["subject_name"],
            "exam_date": exam_date.isoformat(),
            "exam_time": "10:00 AM - 1:00 PM"
        })
        
    return {
        "student_name": current_student["name"],
        "roll_no": current_student["id"],
        "department": current_student["department"],
        "year": current_student["year"],
        "section": current_student["section"],
        "exam_session": "FA-2026 (Regular Exams)",
        "exam_center": "Main Block - Examination Hall B-201",
        "subjects": exam_subjects
    }


@router.get("/api/v1/student/fees")
async def student_fees(
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await ensure_fee_tables(db, current_student["id"])
    
    dues_result = await db.execute(
        text("SELECT tuition_fee, exam_fee, other_fee, paid_amount FROM student_fee_dues WHERE student_id = :sid"),
        {"sid": current_student["id"]}
    )
    dues = dues_result.mappings().first()
    
    ledger_result = await db.execute(
        text("SELECT receipt_no, payment_date, amount, payment_mode, status FROM fee_ledger WHERE student_id = :sid ORDER BY id DESC"),
        {"sid": current_student["id"]}
    )
    ledger = [dict(r) for r in ledger_result.mappings().all()]
    
    total_due = dues["tuition_fee"] + dues["exam_fee"] + dues["other_fee"] - dues["paid_amount"]
    
    return {
        "tuition_fee": dues["tuition_fee"],
        "exam_fee": dues["exam_fee"],
        "other_fee": dues["other_fee"],
        "paid_amount": dues["paid_amount"],
        "total_due": max(0.0, total_due),
        "payment_history": ledger
    }


@router.post("/api/v1/student/fees/pay")
@limiter.limit("5/minute")
async def pay_student_fees(
    request: Request,
    body: FeePaymentIn,
    x_idempotency_key: str | None = Header(None, alias="X-Idempotency-Key"),
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    if settings.ENVIRONMENT == "production":
        raise HTTPException(
            status_code=501,
            detail="Simulated payment gateway is disabled in production environment."
        )

    if x_idempotency_key:
        from app.core.runtime import get_redis
        try:
            redis = await get_redis()
            cached_receipt = await redis.get(f"idempotency:fees:{x_idempotency_key}")
            if cached_receipt:
                receipt_no = cached_receipt.decode("utf-8") if isinstance(cached_receipt, bytes) else cached_receipt
                return {"message": "Payment successful (cached)", "receipt_no": receipt_no}
        except Exception:
            pass  # Fail open if Redis is down

    await ensure_fee_tables(db, current_student["id"])
    
    # Check current outstanding balance and prevent overpayment using FOR UPDATE lock
    dues_result = await db.execute(
        text("SELECT tuition_fee, exam_fee, other_fee, paid_amount FROM student_fee_dues WHERE student_id = :sid FOR UPDATE"),
        {"sid": current_student["id"]}
    )
    dues = dues_result.mappings().first()
    total_due = dues["tuition_fee"] + dues["exam_fee"] + dues["other_fee"] - dues["paid_amount"]
    
    if body.amount > total_due:
        raise HTTPException(status_code=400, detail=f"Amount exceeds outstanding balance of Rs. {total_due:.0f}")
        
    await db.execute(
        text("UPDATE student_fee_dues SET paid_amount = paid_amount + :amt WHERE student_id = :sid"),
        {"amt": body.amount, "sid": current_student["id"]}
    )
    
    receipt_no = f"REC-{uuid.uuid4().hex[:12].upper()}"
    await db.execute(
        text("INSERT INTO fee_ledger (student_id, receipt_no, payment_date, amount, payment_mode, status) "
             "VALUES (:sid, :rec, :dt, :amt, :mode, 'SUCCESS')"),
        {"sid": current_student["id"], "rec": receipt_no, "dt": date.today().isoformat(), "amt": body.amount, "mode": body.mode}
    )
    
    if x_idempotency_key:
        from app.core.runtime import get_redis
        try:
            redis = await get_redis()
            await redis.set(f"idempotency:fees:{x_idempotency_key}", receipt_no, ex=86400)
        except Exception:
            pass

    await db.commit()
    return {"message": "Payment successful", "receipt_no": receipt_no}


@router.get("/api/v1/student/circulars")
async def student_circulars(
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await ensure_circulars_table(db)
    
    result = await db.execute(
        text("SELECT title, description, publish_date, category FROM circulars ORDER BY id DESC")
    )
    return [dict(r) for r in result.mappings().all()]


@router.get("/api/v1/student/notifications")
async def student_notifications_list(
    current_student=Depends(get_current_student),
    db: AsyncSession = Depends(get_db),
):
    await ensure_notifications_seeded(db, current_student["id"])
    
    result = await db.execute(
        text("SELECT id, trigger_event, message_content, sent_at, notification_type FROM notification_log WHERE student_id = :sid ORDER BY sent_at DESC"),
        {"sid": current_student["id"]}
    )
    return [
        {
            "id": r["id"],
            "trigger_event": r["trigger_event"],
            "message_content": r["message_content"],
            "sent_at": r["sent_at"].isoformat() if hasattr(r["sent_at"], "isoformat") else str(r["sent_at"]),
            "notification_type": r["notification_type"]
        }
        for r in result.mappings().all()
    ]
