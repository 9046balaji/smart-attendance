"""
VFSTR Constants — Period times, branch codes, student-ID parser.

Ref: Phase 1 — Timetable & Student Enrollment
"""

import re
from datetime import timedelta, timezone

# ── IST timezone ─────────────────────────────────────────────────────────────
IST = timezone(timedelta(hours=5, minutes=30))

# ── Period bell schedule (R22 regulation) ────────────────────────────────────
PERIOD_TIMES: dict[int, tuple[str, str]] = {
    1: ("08:15", "09:05"),
    2: ("09:05", "09:55"),
    3: ("10:10", "11:00"),  # Break: 09:55-10:10
    4: ("11:00", "11:50"),
    5: ("11:50", "12:40"),
    6: ("13:30", "14:20"),  # Lunch: 12:40-13:30
    7: ("14:20", "15:10"),
    8: ("15:15", "16:05"),
}

# ── Day-of-week mapping (1=Monday … 6=Saturday per new schema) ───────────────
DAY_MAP_V2: dict[str, int] = {
    "MON": 1,
    "MONDAY": 1,
    "TUE": 2,
    "TUESDAY": 2,
    "WED": 3,
    "WEDNESDAY": 3,
    "THU": 4,
    "THURSDAY": 4,
    "FRI": 5,
    "FRIDAY": 5,
    "SAT": 6,
    "SATURDAY": 6,
}

DAY_NAMES_V2: dict[int, str] = {
    1: "Monday",
    2: "Tuesday",
    3: "Wednesday",
    4: "Thursday",
    5: "Friday",
    6: "Saturday",
}


def python_weekday_to_dow(weekday: int) -> int:
    """Convert Python weekday (0=Mon..6=Sun) to DB day_of_week (1=Mon..6=Sat).

    Returns -1 for Sunday, which has no timetable slots in the academic schema.
    """
    if weekday == 6:
        return -1
    return weekday + 1


# ── VFSTR Branch-code mapping (18 B.Tech programmes) ────────────────────────
BRANCH_CODES: dict[str, dict[str, str]] = {
    "CS": {"name": "CSE", "school": "School of Computing"},
    "AI": {"name": "CSE - AI & ML", "school": "School of Computing"},
    "CY": {"name": "CSE - Cyber Security", "school": "School of Computing"},
    "DS": {"name": "CSE - Data Science", "school": "School of Computing"},
    "CB": {"name": "CS & Business Systems", "school": "School of Computing"},
    "IT": {"name": "Information Technology", "school": "School of Computing"},
    "BM": {"name": "Biomedical Engineering", "school": "School of EEE"},
    "EE": {"name": "EEE", "school": "School of EEE"},
    "EC": {"name": "ECE", "school": "School of EEE"},
    "ME": {"name": "Mechanical Engineering", "school": "School of Civil/Mech/Chem"},
    "CH": {"name": "Chemical Engineering", "school": "School of Civil/Mech/Chem"},
    "CE": {"name": "Civil Engineering", "school": "School of Civil/Mech/Chem"},
    "RA": {"name": "Robotics & Automation", "school": "School of Civil/Mech/Chem"},
    "TT": {"name": "Textile Technology", "school": "School of Civil/Mech/Chem"},
    "BT": {"name": "Biotechnology", "school": "School of Natural Sciences"},
    "BI": {"name": "Bioinformatics", "school": "School of Natural Sciences"},
    "FT": {"name": "Food Technology", "school": "School of Natural Sciences"},
    "AG": {"name": "Agriculture Engineering", "school": "School of Natural Sciences"},
}

# Branch-code aliases for legacy / alternative codes used in older XLSX sheets
BRANCH_CODE_ALIASES: dict[str, str] = {
    "FA": "AI",  # 'FA' prefix used in some student IDs for AI & ML
    "FC": "CS",
    "FY": "CY",
    "FD": "DS",
    "FB": "CB",
}

# ── Student ID regex: YYXBBSSS ──────────────────────────────────────────────
# Examples: 241FA18001, 221CS04023
_STUDENT_ID_PATTERN = re.compile(
    r"^(?P<admission_year>\d{2})"
    r"(?P<study_year>[1-4])"
    r"(?P<branch_code>[A-Z]{2})"
    r"(?P<section_number>\d{2})"
    r"(?P<roll_number>\d{3})$"
)


def parse_student_id(student_id: str) -> dict:
    """Parse VFSTR student ID format: YYXBBSSNNN (e.g. 241FA18001).

    Format breakdown:
        YY  = admission year (2 digits) → 24 → 2024
        X   = year of study (1 digit)   → 1 → I year
        BB  = branch code (2 chars)     → FA → AI & ML (via alias)
        SS  = section number (2 digits) → 18
        NNN = roll number (3 digits)    → 001

    Returns:
        dict with keys: admission_year, study_year, branch_code,
                        section_number, roll_number, raw

    Raises:
        ValueError: if student_id is None, empty, or doesn't match the pattern.
    """
    if not student_id or not isinstance(student_id, str):
        raise ValueError("student_id must be a non-empty string")

    sid = student_id.strip().upper()
    if len(sid) != 10:
        raise ValueError(
            f"Invalid student ID '{sid}': expected 10 characters, got {len(sid)}"
        )

    m = _STUDENT_ID_PATTERN.match(sid)
    if not m:
        raise ValueError(
            f"Invalid student ID '{sid}': does not match pattern YYXBBSSNNN (e.g. 241FA18001)"
        )

    admission_yy = int(m.group("admission_year"))
    study_year = int(m.group("study_year"))
    branch_code = m.group("branch_code")
    section_number = m.group("section_number")
    roll_number = m.group("roll_number")

    # Validate study year
    if study_year < 1 or study_year > 4:
        raise ValueError(
            f"Invalid study year '{study_year}' in student ID '{sid}': must be 1-4"
        )

    # Resolve branch code alias
    resolved_branch = BRANCH_CODE_ALIASES.get(branch_code, branch_code)

    # Validate branch code exists
    if resolved_branch not in BRANCH_CODES:
        raise ValueError(
            f"Unknown branch code '{branch_code}' in student ID '{sid}'. "
            f"Known codes: {', '.join(sorted(BRANCH_CODES.keys()))}"
        )

    # Derive full admission year
    century = 2000 if admission_yy < 80 else 1900
    admission_year = century + admission_yy

    return {
        "raw": sid,
        "admission_year": admission_year,
        "study_year": study_year,
        "branch_code": resolved_branch,
        "original_branch_code": branch_code,
        "section_number": section_number,
        "roll_number": roll_number,
    }
