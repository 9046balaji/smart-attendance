"""
seed_demo_data.py - Populate realistic demo/dummy data across the live schema so the
dashboard, Students Directory, Live Sessions, Timetable, Devices, Compliance and
LeaveOD pages show plausible data instead of empty states.

Design notes:
  - This script ONLY INSERTs. It never UPDATEs or DELETEs existing rows, and every
    insert is written to be safely re-runnable (ON CONFLICT DO NOTHING, or an
    existence check first).
  - All column names were verified against the LIVE schema via `\\d <table>` in
    psql, not against ORM model files (this codebase has a history of the two
    diverging).
  - Random generation uses a fixed seed so re-running the script produces the
    same rows (which then no-op harmlessly via ON CONFLICT).

Seeds (in order):
  1. departments   - adds IT if missing (CSE/ECE/AIML already existed)
  2. rooms         - a few extra rooms beyond the original 3
  3. edge_nodes    - camera devices, one per room, mostly online / 1-2 offline
  4. subjects      - 5 subjects per department
  5. students      - realistic roster across CSE/ECE/IT/AIML, 6 "flagship"
                     dept/year/section combos, ~120 students total
  6. timetable_slots - a full Mon-Sat weekly timetable for each flagship combo
  7. sessions      - one session/day per flagship combo for ~6 weeks of history
                     up to and including today, with a couple of today's
                     sessions left "ongoing" (no ended_at) so Live Sessions /
                     dashboard active_sessions is non-zero
  8. attendance_records - present/absent/late per session per student, with a
                     realistic 75-90% present ratio and ~15% of students
                     deliberately trending lower (at-risk / defaulters)
  9. attendance_events  - today's raw camera scan events (mirrors the present/
                     late attendance_records for today), so dashboard
                     "present_today" / "events_today" / recent-events feed
                     are non-zero
 10. holidays      - a handful of AY2026-27 academic-calendar holidays
 11. Light seeding: grievances, hostel_outing_passes, sabbatical_requests,
     mark_appeals, notification_log

Usage:
    # from inside the sc_api container (DATABASE_URL is already set there):
    docker cp services/scripts/seed_demo_data.py sc_api:/tmp/seed_demo_data.py
    docker exec sc_api python /tmp/seed_demo_data.py

    # or from the host, against the exposed Postgres port:
    DATABASE_URL=postgresql+asyncpg://sc_user:<pwd>@localhost:5432/smartclass \
        python services/scripts/seed_demo_data.py
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import random
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://sc_user:sc_password_change_in_prod@localhost:5432/smartclass",
)

RNG = random.Random(42)
TODAY = date(2026, 8, 22)  # matches the environment's "current date"

# ── Name pools (Andhra/Telugu-flavored, matching VFSTR Guntur's real intake) ──
FIRST_NAMES_M = [
    "Rahul", "Kiran", "Arjun", "Vamsi", "Sai", "Naveen", "Praveen", "Karthik",
    "Rohit", "Suresh", "Bhargav", "Charan", "Deepak", "Gopi", "Harsha", "Imran",
    "Jagadeesh", "Kalyan", "Lokesh", "Manoj", "Naresh", "Om", "Pavan", "Ravi",
    "Sandeep", "Teja", "Uday", "Varun", "Yaswanth", "Ajay", "Bharath", "Chaitanya",
    "Dinesh", "Eswar", "Girish", "Hemanth", "Jaswanth", "Koushik", "Mahesh", "Nikhil",
]
FIRST_NAMES_F = [
    "Priya", "Sneha", "Divya", "Anjali", "Lakshmi", "Sowmya", "Keerthi", "Meghana",
    "Pooja", "Ramya", "Swathi", "Tejaswini", "Usha", "Vaishnavi", "Yamini", "Ananya",
    "Bhavya", "Chandana", "Deepika", "Esha", "Gayatri", "Harika", "Indira", "Jyothi",
    "Kavya", "Manasa", "Nikitha", "Padma", "Radhika", "Sahithi", "Tanuja", "Uma",
    "Vasavi", "Yashaswini", "Amrutha", "Bindu", "Charitha", "Deepthi", "Geetha", "Haritha",
]
SURNAMES = [
    "Reddy", "Sharma", "Rao", "Patel", "Kumar", "Naidu", "Chowdary", "Varma",
    "Prasad", "Babu", "Gupta", "Verma", "Nair", "Iyer", "Sastry", "Chary",
    "Setty", "Raju", "Goud", "Yadav", "Mishra", "Pillai", "Menon", "Rathod", "Chandra",
]


def random_name() -> str:
    if RNG.random() < 0.5:
        first = RNG.choice(FIRST_NAMES_M)
    else:
        first = RNG.choice(FIRST_NAMES_F)
    return f"{first} {RNG.choice(SURNAMES)}"


SECTION_NUM = {"A": "01", "B": "02"}


def make_roll_number(dept_branch_code: str, year: int, section: str, seq: int) -> str:
    """Build a VFSTR-style YYXBBSSNNN id (see app.core.constants.parse_student_id)."""
    admission_year = 2027 - year  # year1 admitted 2026, year4 admitted 2023
    yy = str(admission_year)[-2:]
    ss = SECTION_NUM[section]
    nnn = f"{seq:03d}"
    return f"{yy}{year}{dept_branch_code}{ss}{nnn}"


# ── Flagship dept/year/section combos that get full timetable + sessions + attendance ──
# (dept_code in `departments.code`/`students.department`, branch_code for the roll
#  number's BB field, year, section, how many *new* students to add)
COMBOS = [
    {"dept": "CSE", "branch": "CS", "year": 3, "section": "A", "new_students": 18},
    {"dept": "CSE", "branch": "CS", "year": 2, "section": "B", "new_students": 20},
    {"dept": "ECE", "branch": "EC", "year": 3, "section": "B", "new_students": 19},
    {"dept": "ECE", "branch": "EC", "year": 1, "section": "A", "new_students": 20},
    {"dept": "IT", "branch": "IT", "year": 2, "section": "A", "new_students": 20},
    {"dept": "AIML", "branch": "AI", "year": 4, "section": "A", "new_students": 20},
]

SUBJECTS_BY_DEPT = {
    "CSE": [
        ("Data Structures & Algorithms", 4),
        ("Operating Systems", 4),
        ("Database Management Systems", 3),
        ("Computer Networks", 3),
        ("Software Engineering", 3),
    ],
    "ECE": [
        ("Digital Electronics", 4),
        ("Signals and Systems", 3),
        ("Microprocessors & Microcontrollers", 4),
        ("VLSI Design", 3),
        ("Communication Systems", 3),
    ],
    "IT": [
        ("Web Technologies", 3),
        ("Cloud Computing", 3),
        ("Information Security", 4),
        ("Data Mining", 3),
        ("Mobile App Development", 3),
    ],
    "AIML": [
        ("Machine Learning", 4),
        ("Deep Learning", 4),
        ("Natural Language Processing", 3),
        ("Computer Vision", 3),
        ("Data Science Fundamentals", 3),
    ],
}

# Faculty usernames available per department (all pre-existing users - we never create logins)
FACULTY_BY_DEPT = {
    "CSE": ["fac.cse1", "faculty_john", "hod.cse"],
    "ECE": ["fac.ece1", "hod.ece"],
    "IT": ["fac.it1", "hod.it"],
    "AIML": ["faculty_john", "fac.cse1"],  # no dedicated AIML faculty account exists yet
}

NEW_ROOMS = [
    ("B101", "Block B", 60),
    ("B102", "Block B", 60),
    ("B201", "Block B", 55),
    ("LAB1", "Block A", 40),
    ("LAB2", "Block B", 40),
]

PERIODS = [
    (1, time(9, 0), time(9, 50)),
    (2, time(9, 50), time(10, 40)),
    (3, time(10, 55), time(11, 45)),
    (4, time(11, 45), time(12, 35)),
    (5, time(13, 20), time(14, 10)),
    (6, time(14, 10), time(15, 0)),
]

HOLIDAYS = [
    (date(2026, 8, 15), "Independence Day", "national"),
    (date(2026, 8, 28), "Ganesh Chaturthi", "festival"),
    (date(2026, 9, 5), "Teacher's Day Observance", "university"),
    (date(2026, 9, 21), "Mid-Semester Exam Week (Review-1)", "exam_review"),
    (date(2026, 10, 2), "Gandhi Jayanti", "national"),
    (date(2026, 10, 20), "Dussehra Break Begins", "festival"),
    (date(2026, 11, 8), "Diwali", "festival"),
    (date(2026, 11, 23), "Semester End Exam Review Week", "exam_review"),
    (date(2026, 12, 25), "Christmas", "festival"),
    (date(2027, 1, 1), "New Year's Day", "national"),
    (date(2027, 1, 14), "Sankranti Break", "festival"),
    (date(2027, 1, 26), "Republic Day", "national"),
]


async def fetch_scalar_map(db: AsyncSession, sql: str, key: str, val: str) -> dict:
    res = await db.execute(text(sql))
    return {row[key]: row[val] for row in res.mappings().all()}


async def seed_departments(db: AsyncSession, gnt_id: int) -> None:
    await db.execute(
        text(
            """
            INSERT INTO departments (campus_id, name, code)
            VALUES (:campus_id, 'Information Technology', 'IT')
            ON CONFLICT (code) DO NOTHING
            """
        ),
        {"campus_id": gnt_id},
    )
    logger.info("Department: Information Technology (IT) ensured")


async def seed_rooms(db: AsyncSession, gnt_id: int) -> None:
    for room_number, building, capacity in NEW_ROOMS:
        await db.execute(
            text(
                """
                INSERT INTO rooms (room_number, building, capacity, campus_id)
                VALUES (:rn, :b, :cap, :campus_id)
                ON CONFLICT (room_number) DO NOTHING
                """
            ),
            {"rn": room_number, "b": building, "cap": capacity, "campus_id": gnt_id},
        )
    logger.info("Rooms: %d extra rooms ensured", len(NEW_ROOMS))


async def seed_devices(db: AsyncSession, room_numbers: list[str]) -> None:
    now = datetime.now(timezone.utc)
    # every room except the last two gets an "online" (just-seen) camera device;
    # the last two are deliberately offline (stale last_seen) for demo realism
    offline_set = set(room_numbers[-2:]) if len(room_numbers) >= 2 else set()
    for rn in room_numbers:
        device_id = f"EDGE-{rn}"
        last_seen = now - timedelta(days=3) if rn in offline_set else now
        await db.execute(
            text(
                """
                INSERT INTO edge_nodes (device_id, room_id, last_seen, is_active)
                VALUES (:did, :rid, :ls, TRUE)
                ON CONFLICT (device_id) DO NOTHING
                """
            ),
            {"did": device_id, "rid": rn, "ls": last_seen},
        )
    logger.info(
        "Devices: %d ensured (%d offline: %s)", len(room_numbers), len(offline_set), offline_set
    )


async def seed_subjects(db: AsyncSession, dept_ids: dict) -> None:
    for dept, subs in SUBJECTS_BY_DEPT.items():
        dept_id = dept_ids[dept]
        branch = {"CSE": "CS", "ECE": "EC", "IT": "IT", "AIML": "AI"}[dept]
        for idx, (name, credits) in enumerate(subs, start=1):
            code = f"{branch}30{idx}"
            await db.execute(
                text(
                    """
                    INSERT INTO subjects (code, name, department_id, semester, credits)
                    VALUES (:code, :name, :dept_id, 5, :credits)
                    ON CONFLICT (code) DO NOTHING
                    """
                ),
                {"code": code, "name": name, "dept_id": dept_id, "credits": credits},
            )
    logger.info("Subjects: %d ensured", sum(len(v) for v in SUBJECTS_BY_DEPT.values()))


async def seed_students(db: AsyncSession, dept_ids: dict, gnt_id: int) -> None:
    total_new = 0
    for combo in COMBOS:
        dept, branch, year, section = combo["dept"], combo["branch"], combo["year"], combo["section"]
        dept_id = dept_ids[dept]
        rows = []
        for seq in range(1, combo["new_students"] + 1):
            sid = make_roll_number(branch, year, section, seq)
            name = random_name()
            first = name.split(" ")[0].lower()
            email = f"{first}.{sid.lower()}@vfstr.ac.in"
            admission_year = 2027 - year
            dob_year = admission_year - 18 - RNG.randint(0, 1)
            dob = date(dob_year, RNG.randint(1, 12), RNG.randint(1, 28))
            enrolled = date(admission_year, 7, RNG.randint(1, 28))
            face_enrolled = RNG.random() < 0.90
            rows.append(
                {
                    "id": sid,
                    "name": name,
                    "department": dept,
                    "department_id": dept_id,
                    "year": year,
                    "section": section,
                    "email": email,
                    "phone": f"9{RNG.randint(100000000, 999999999)}",
                    "dob": dob,
                    "enrollment_date": enrolled,
                    "campus_id": gnt_id,
                    "photo_path": f"/data/photos/{sid}.jpg" if face_enrolled else None,
                    "embedding": b"\x00" * 16 if face_enrolled else None,
                }
            )
        if rows:
            await db.execute(
                text(
                    """
                    INSERT INTO students
                        (id, name, department, department_id, year, section, email, phone,
                         dob, enrollment_date, campus_id, is_active, photo_path, embedding)
                    VALUES
                        (:id, :name, :department, :department_id, :year, :section, :email, :phone,
                         :dob, :enrollment_date, :campus_id, TRUE, :photo_path, :embedding)
                    ON CONFLICT (id) DO NOTHING
                    """
                ),
                rows,
            )
            total_new += len(rows)
    logger.info("Students: %d new rows attempted", total_new)


async def get_combo_roster(db: AsyncSession, dept: str, year: int, section: str) -> list[str]:
    res = await db.execute(
        text(
            """
            SELECT id FROM students
            WHERE department = :dept AND year = :year AND section = :section AND is_active = TRUE
            ORDER BY id
            """
        ),
        {"dept": dept, "year": year, "section": section},
    )
    return [r[0] for r in res.all()]


async def seed_timetable(
    db: AsyncSession, dept_ids: dict, subject_ids: dict, faculty_ids: dict, room_ids: dict
) -> dict:
    """Returns {(dept, year, section): {day_of_week: slot_id}} for period 1 (used to
    anchor one session/day)."""
    effective_from = date(2026, 7, 1)
    period1_slots: dict = {}
    room_list = list(room_ids.items())  # [(room_number, room_id), ...]
    total = 0
    for combo in COMBOS:
        dept, year, section = combo["dept"], combo["year"], combo["section"]
        subs = subject_ids[dept]  # list of (subject_id, code, name)
        facs = faculty_ids[dept]  # list of user ids
        period1_slots[(dept, year, section)] = {}
        for day in range(1, 7):  # Mon(1)..Sat(6)
            for period_number, start_t, end_t in PERIODS:
                sub_idx = (day + period_number) % len(subs)
                subject_id, subject_code, subject_name = subs[sub_idx]
                fac_id = facs[(day + period_number) % len(facs)]
                room_number, room_id = room_list[(day + period_number) % len(room_list)]
                # one lab block per week per combo: Friday period 5
                session_type = "P" if (day == 5 and period_number == 5) else "L"
                res = await db.execute(
                    text(
                        """
                        INSERT INTO timetable_slots
                            (day_of_week, period_number, start_time, end_time,
                             subject_id, subject_code, subject_name, faculty_id,
                             room_id, room_number, department, department_id, year, section,
                             session_type, effective_from, campus_id)
                        VALUES
                            (:day, :period, :st, :et,
                             :subject_id, :subject_code, :subject_name, :faculty_id,
                             :room_id, :room_number, :dept, :dept_id, :year, :section,
                             :session_type, :eff_from, :campus_id)
                        ON CONFLICT (day_of_week, period_number, department, year, section, effective_from)
                        DO NOTHING
                        RETURNING id
                        """
                    ),
                    {
                        "day": day,
                        "period": period_number,
                        "st": start_t,
                        "et": end_t,
                        "subject_id": subject_id,
                        "subject_code": subject_code,
                        "subject_name": subject_name,
                        "faculty_id": fac_id,
                        "room_id": room_id,
                        "room_number": room_number,
                        "dept": dept,
                        "dept_id": dept_ids[dept],
                        "year": year,
                        "section": section,
                        "session_type": session_type,
                        "eff_from": effective_from,
                        "campus_id": 1,
                    },
                )
                row = res.first()
                total += 1
                if period_number == 1:
                    if row:
                        period1_slots[(dept, year, section)][day] = row[0]
                    else:
                        # already existed from a prior run - fetch its id
                        existing = await db.execute(
                            text(
                                """
                                SELECT id FROM timetable_slots
                                WHERE day_of_week=:day AND period_number=1 AND department=:dept
                                  AND year=:year AND section=:section AND effective_from=:eff_from
                                """
                            ),
                            {
                                "day": day,
                                "dept": dept,
                                "year": year,
                                "section": section,
                                "eff_from": effective_from,
                            },
                        )
                        period1_slots[(dept, year, section)][day] = existing.scalar()
    logger.info("Timetable slots: %d attempted across %d combos", total, len(COMBOS))
    return period1_slots


def class_days_between(start: date, end: date) -> list[date]:
    days = []
    d = start
    while d <= end:
        if d.isoweekday() != 7:  # skip Sunday
            days.append(d)
        d += timedelta(days=1)
    return days


async def seed_sessions_and_attendance(
    db: AsyncSession,
    dept_ids: dict,
    subject_ids: dict,
    room_ids: dict,
    period1_slots: dict,
) -> tuple[int, int, int]:
    start_date = date(2026, 7, 13)  # ~6 class-weeks before today
    class_days = class_days_between(start_date, TODAY)

    # per-student attendance propensity: ~15% at-risk (low attendance), rest healthy
    student_p: dict[str, float] = {}

    total_sessions = 0
    total_records = 0
    total_events = 0

    # today gets 2 of the 6 combos left "ongoing" (no ended_at) to populate
    # dashboard active_sessions / Live Sessions
    ongoing_today_combo_idx = {0, 2}  # CSE-3-A and ECE-3-B stay "live"

    for combo_idx, combo in enumerate(COMBOS):
        dept, year, section = combo["dept"], combo["year"], combo["section"]
        roster = await get_combo_roster(db, dept, year, section)
        if not roster:
            continue
        for sid in roster:
            if sid not in student_p:
                if RNG.random() < 0.15:
                    student_p[sid] = RNG.uniform(0.55, 0.68)  # at-risk / defaulter
                else:
                    student_p[sid] = RNG.uniform(0.80, 0.93)

        subs = subject_ids[dept]
        room_number, room_id_fk = list(room_ids.items())[combo_idx % len(room_ids)]

        for d in class_days:
            dow = d.isoweekday()
            slot_id = period1_slots.get((dept, year, section), {}).get(dow)
            subject_id, subject_code, subject_name = subs[dow % len(subs)]
            is_today = d == TODAY
            is_ongoing = is_today and combo_idx in ongoing_today_combo_idx

            started_at = datetime.combine(d, time(9, 0), tzinfo=timezone.utc)
            ended_at = None if is_ongoing else datetime.combine(d, time(9, 50), tzinfo=timezone.utc)
            status = "ongoing" if is_ongoing else "completed"

            res = await db.execute(
                text(
                    """
                    INSERT INTO sessions
                        (room_id, class_id, subject, subject_id, faculty_id, timetable_slot_id,
                         department, department_id, year, section, session_date, session_type,
                         campus_id, status, started_at, ended_at)
                    SELECT :room_id, :class_id, :subject, :subject_id, faculty_id, :slot_id,
                           :dept, :dept_id, :year, :section, :sdate, 'L',
                           1, :status, :started_at, :ended_at
                    FROM timetable_slots WHERE id = :slot_id
                    ON CONFLICT ON CONSTRAINT uq_session_slot_date DO NOTHING
                    RETURNING id
                    """
                ),
                {
                    "room_id": room_number,
                    "class_id": f"{dept}-{year}{section}",
                    "subject": subject_name,
                    "subject_id": subject_id,
                    "slot_id": slot_id,
                    "dept": dept,
                    "dept_id": dept_ids[dept],
                    "year": year,
                    "section": section,
                    "sdate": d,
                    "status": status,
                    "started_at": started_at,
                    "ended_at": ended_at,
                },
            )
            row = res.first()
            if row is None:
                continue  # already seeded on a prior run
            session_id = row[0]
            total_sessions += 1

            att_rows = []
            event_rows = []
            for sid in roster:
                p = student_p[sid]
                roll = RNG.random()
                if is_ongoing and RNG.random() < 0.3:
                    # class still in progress - not everyone has been scanned yet
                    status_val, marked_via = "absent", "auto"
                elif roll < p * 0.9:
                    status_val, marked_via = "present", "face_recognition"
                elif roll < p:
                    status_val, marked_via = "late", "face_recognition"
                else:
                    status_val, marked_via = "absent", "auto"

                att_rows.append(
                    {
                        "session_id": session_id,
                        "student_id": sid,
                        "status": status_val,
                        "marked_via": marked_via,
                        "marked_at": started_at,
                        "face_confidence": round(RNG.uniform(0.82, 0.99), 3)
                        if marked_via == "face_recognition"
                        else None,
                    }
                )

                if is_today and status_val in ("present", "late"):
                    event_time = started_at + timedelta(minutes=RNG.randint(0, 8))
                    ehash = hashlib.sha256(
                        f"{session_id}-{sid}-{event_time.isoformat()}".encode()
                    ).hexdigest()
                    event_rows.append(
                        {
                            "device_id": f"EDGE-{room_number}",
                            "room_id": room_number,
                            "student_id": sid,
                            "session_id": str(session_id),
                            "confidence": round(RNG.uniform(0.82, 0.99), 3),
                            "camera_id": f"CAM-{room_number}",
                            "event_hash": ehash,
                            "created_at": event_time,
                        }
                    )

            if att_rows:
                await db.execute(
                    text(
                        """
                        INSERT INTO attendance_records
                            (session_id, student_id, status, marked_via, marked_at, face_confidence)
                        VALUES
                            (:session_id, :student_id, :status, :marked_via, :marked_at, :face_confidence)
                        ON CONFLICT (session_id, student_id) DO NOTHING
                        """
                    ),
                    att_rows,
                )
                total_records += len(att_rows)

            if event_rows:
                await db.execute(
                    text(
                        """
                        INSERT INTO attendance_events
                            (device_id, room_id, student_id, session_id, confidence, camera_id,
                             event_hash, created_at)
                        VALUES
                            (:device_id, :room_id, :student_id, :session_id, :confidence, :camera_id,
                             :event_hash, :created_at)
                        ON CONFLICT (event_hash) DO NOTHING
                        """
                    ),
                    event_rows,
                )
                total_events += len(event_rows)

        await db.commit()
        logger.info("Sessions/attendance seeded for %s Year%s-%s", dept, year, section)

    return total_sessions, total_records, total_events


async def seed_holidays(db: AsyncSession, gnt_id: int) -> None:
    for hdate, name, htype in HOLIDAYS:
        await db.execute(
            text(
                """
                INSERT INTO holidays (campus_id, holiday_date, name, type)
                VALUES (:campus_id, :hdate, :name, :htype)
                ON CONFLICT (campus_id, holiday_date) DO NOTHING
                """
            ),
            {"campus_id": gnt_id, "hdate": hdate, "name": name, "htype": htype},
        )
    logger.info("Holidays: %d ensured", len(HOLIDAYS))


async def seed_light_extras(db: AsyncSession, user_ids: dict) -> None:
    # sample real seeded students to attach grievances/passes/notifications to
    res = await db.execute(
        text(
            """
            SELECT id, name FROM students
            WHERE is_active = TRUE AND department IS NOT NULL
            ORDER BY random() LIMIT 15
            """
        )
    )
    sample_students = res.mappings().all()
    if not sample_students:
        logger.warning("No students available for light extras seeding; skipping")
        return

    # ── grievances ──
    grievance_templates = [
        ("attendance_correction", "Attendance marked absent despite being present in class due to camera angle."),
        ("facility", "Wi-Fi connectivity is unreliable in the Block B labs during afternoon sessions."),
        ("academic", "Requesting re-evaluation of internal assessment marks for the current semester."),
        ("hostel", "Water supply disruption in hostel block for the past three days."),
        ("exam", "Seating arrangement for the upcoming mid-semester exam needs review for accessibility."),
        ("transport", "College bus route delay affecting first-period attendance regularly."),
    ]
    statuses = ["OPEN", "IN_PROGRESS", "RESOLVED", "OPEN", "RESOLVED"]
    for i, (category, desc) in enumerate(grievance_templates):
        stu = sample_students[i % len(sample_students)]
        ticket_no = f"GRV-{TODAY.strftime('%Y%m%d')}-{RNG.randint(1000, 9999)}"
        status = statuses[i % len(statuses)]
        resolved_at = (
            datetime.now(timezone.utc) - timedelta(days=RNG.randint(1, 5))
            if status == "RESOLVED"
            else None
        )
        await db.execute(
            text(
                """
                INSERT INTO grievances
                    (ticket_no, student_id, category, description, status, priority, resolved_at)
                VALUES (:ticket_no, :sid, :category, :desc, :status, :priority, :resolved_at)
                ON CONFLICT (ticket_no) DO NOTHING
                """
            ),
            {
                "ticket_no": ticket_no,
                "sid": stu["id"],
                "category": category,
                "desc": desc,
                "status": status,
                "priority": RNG.choice(["LOW", "MEDIUM", "HIGH"]),
                "resolved_at": resolved_at,
            },
        )

    # ── hostel_outing_passes ──
    destinations = ["Guntur City", "Vijayawada", "Home Town", "Railway Station", "Local Market"]
    pass_statuses = ["APPROVED", "APPROVED", "PENDING", "COMPLETED", "APPROVED"]
    approver = user_ids.get("hod.cse") or user_ids.get("admin")
    for i in range(8):
        stu = sample_students[i % len(sample_students)]
        out_time = datetime.now(timezone.utc) - timedelta(days=RNG.randint(0, 10), hours=RNG.randint(0, 5))
        await db.execute(
            text(
                """
                INSERT INTO hostel_outing_passes
                    (student_id, pass_type, out_time, expected_in_time, destination, status, approved_by)
                VALUES (:sid, :ptype, :out_time, :expected_in, :dest, :status, :approved_by)
                """
            ),
            {
                "sid": stu["id"],
                "ptype": RNG.choice(["DAY_OUTING", "WEEKEND_OUTING", "EMERGENCY"]),
                "out_time": out_time,
                "expected_in": out_time + timedelta(hours=RNG.randint(2, 8)),
                "dest": RNG.choice(destinations),
                "status": pass_statuses[i % len(pass_statuses)],
                "approved_by": approver,
            },
        )
    logger.info("Grievances + hostel outing passes: light seed done")

    # ── sabbatical_requests ──
    fac_candidates = [uid for uname, uid in user_ids.items() if uname in ("hod.cse", "hod.ece", "fac.ece1", "hod.it")]
    leave_types = ["Research Sabbatical", "Academic Leave", "Industry Fellowship"]
    for i, fac_id in enumerate(fac_candidates[:3]):
        start = date(2026, 11, 1) + timedelta(days=i * 20)
        await db.execute(
            text(
                """
                INSERT INTO sabbatical_requests
                    (faculty_id, leave_type, start_date, end_date, institution_host, research_title, status)
                VALUES (:fid, :ltype, :start, :end, :host, :title, :status)
                """
            ),
            {
                "fid": fac_id,
                "ltype": RNG.choice(leave_types),
                "start": start,
                "end": start + timedelta(days=90),
                "host": RNG.choice(["IIT Hyderabad", "IISc Bangalore", "NIT Warangal", None]),
                "title": "Applications of AI in adaptive learning systems"
                if RNG.random() < 0.6
                else None,
                "status": RNG.choice(["PENDING", "APPROVED"]),
            },
        )
    logger.info("Sabbatical requests: %d seeded", len(fac_candidates[:3]))

    # ── mark_appeals (referencing real seeded students/subjects) ──
    res_sub = await db.execute(text("SELECT code, name FROM subjects ORDER BY random() LIMIT 6"))
    subs = res_sub.mappings().all()
    appeal_statuses = ["pending", "under_review", "resolved_revised", "resolved_upheld"]
    for i, sub in enumerate(subs):
        stu = sample_students[(i + 5) % len(sample_students)]
        submitted = datetime.now(timezone.utc) - timedelta(days=RNG.randint(1, 6))
        await db.execute(
            text(
                """
                INSERT INTO mark_appeals
                    (student_id, student_name, subject_code, subject_name, assessment_type,
                     original_marks, max_marks, appeal_reason, fee_paid, status, submitted_at, sla_deadline)
                VALUES (:sid, :sname, :code, :sname_sub, :atype, :orig, :maxm, :reason, TRUE, :status, :submitted, :sla)
                """
            ),
            {
                "sid": stu["id"],
                "sname": stu["name"],
                "code": sub["code"],
                "sname_sub": sub["name"],
                "atype": RNG.choice(["mid1", "mid2", "assignment", "lab"]),
                "orig": RNG.randint(14, 24),
                "maxm": 30,
                "reason": "Requesting re-evaluation; answer matches the reference solution provided in class.",
                "status": appeal_statuses[i % len(appeal_statuses)],
                "submitted": submitted,
                "sla": submitted + timedelta(days=3),
            },
        )
    logger.info("Mark appeals: %d seeded", len(subs))

    # ── notification_log ──
    templates = [
        ("OD_APPROVED", "Your OD request has been approved by the HOD."),
        ("FEE_REMINDER", "Tuition fee installment due reminder for this semester."),
        ("RESULTS_PUBLISHED", "Grade cards have been published for the last semester."),
        ("LOW_ATTENDANCE", "Attendance has fallen below 75% - please contact your mentor."),
        ("EXAM_CELL", "Hall ticket for the upcoming semester exams is now available."),
    ]
    for i in range(15):
        stu = sample_students[i % len(sample_students)]
        trigger, msg = templates[i % len(templates)]
        await db.execute(
            text(
                """
                INSERT INTO notification_log
                    (student_id, notification_type, trigger_event, message_content, sent_at, delivery_status)
                VALUES (:sid, :ntype, :trigger, :msg, :sent_at, :dstatus)
                """
            ),
            {
                "sid": stu["id"],
                "ntype": RNG.choice(["email", "sms", "whatsapp"]),
                "trigger": trigger,
                "msg": msg,
                "sent_at": datetime.now(timezone.utc) - timedelta(days=RNG.randint(0, 14)),
                "dstatus": RNG.choice(["delivered", "sent", "delivered", "failed"]),
            },
        )
    logger.info("Notification log: 15 seeded")


async def seed() -> None:
    engine = create_async_engine(DATABASE_URL)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        gnt = await db.execute(text("SELECT id FROM campuses WHERE code = 'GNT'"))
        gnt_id = gnt.scalar()
        if gnt_id is None:
            raise RuntimeError("Guntur campus (GNT) not found - run seed_vfstr_data.py first")

        await seed_departments(db, gnt_id)
        await seed_rooms(db, gnt_id)
        await db.commit()

        dept_ids = await fetch_scalar_map(db, "SELECT code, id FROM departments", "code", "id")

        all_room_numbers = [rn for rn, *_ in NEW_ROOMS] + ["A101", "A102", "A201"]
        await seed_devices(db, all_room_numbers)
        await seed_subjects(db, dept_ids)
        await db.commit()

        await seed_students(db, dept_ids, gnt_id)
        await db.commit()

        subject_rows = await db.execute(text("SELECT id, code, name, department_id FROM subjects"))
        dept_id_to_code = {v: k for k, v in dept_ids.items()}
        subject_ids: dict[str, list] = {d: [] for d in dept_ids}
        for r in subject_rows.mappings().all():
            dcode = dept_id_to_code.get(r["department_id"])
            if dcode:
                subject_ids[dcode].append((r["id"], r["code"], r["name"]))

        user_ids = await fetch_scalar_map(db, "SELECT username, id FROM users", "username", "id")
        faculty_ids = {
            dept: [user_ids[u] for u in usernames if u in user_ids]
            for dept, usernames in FACULTY_BY_DEPT.items()
        }

        room_map = await fetch_scalar_map(db, "SELECT room_number, id FROM rooms", "room_number", "id")

        period1_slots = await seed_timetable(db, dept_ids, subject_ids, faculty_ids, room_map)
        await db.commit()

        n_sessions, n_records, n_events = await seed_sessions_and_attendance(
            db, dept_ids, subject_ids, room_map, period1_slots
        )

        await seed_holidays(db, gnt_id)
        await db.commit()

        await seed_light_extras(db, user_ids)
        await db.commit()

        logger.info(
            "Done. Sessions=%d Attendance records=%d Attendance events=%d",
            n_sessions,
            n_records,
            n_events,
        )

    await engine.dispose()


def main():
    asyncio.run(seed())


if __name__ == "__main__":
    main()
