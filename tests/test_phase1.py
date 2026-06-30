"""
Phase 1 Unit Tests — parse_student_id, timetable XLSX parser, session generator.

Run:  pytest tests/test_phase1.py -v
"""

import os
import sys
from datetime import date
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock

import pytest

# Ensure the app package is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "services", "api"))

from app.core.constants import (
    BRANCH_CODE_ALIASES,
    BRANCH_CODES,
    PERIOD_TIMES,
    parse_student_id,
)

# ═══════════════════════════════════════════════════════════════════════════════
#  parse_student_id()
# ═══════════════════════════════════════════════════════════════════════════════


class TestParseStudentId:
    """Tests for VFSTR student ID parser."""

    def test_valid_standard_id(self):
        result = parse_student_id("241FA18001")
        assert result["admission_year"] == 2024
        assert result["study_year"] == 1
        assert result["branch_code"] == "AI"  # FA → AI via alias
        assert result["original_branch_code"] == "FA"
        assert result["section_number"] == "18"
        assert result["roll_number"] == "001"
        assert result["raw"] == "241FA18001"

    def test_valid_cs_id(self):
        result = parse_student_id("221CS04023")
        assert result["admission_year"] == 2022
        assert result["study_year"] == 1
        assert result["branch_code"] == "CS"
        assert result["section_number"] == "04"
        assert result["roll_number"] == "023"

    def test_valid_ec_id(self):
        result = parse_student_id("232EC01100")
        assert result["admission_year"] == 2023
        assert result["study_year"] == 2
        assert result["branch_code"] == "EC"
        assert result["section_number"] == "01"
        assert result["roll_number"] == "100"

    def test_valid_fourth_year(self):
        result = parse_student_id("204ME02050")
        assert result["admission_year"] == 2020
        assert result["study_year"] == 4
        assert result["branch_code"] == "ME"

    def test_alias_resolution_fb_to_cb(self):
        result = parse_student_id("241FB10001")
        assert result["branch_code"] == "CB"
        assert result["original_branch_code"] == "FB"

    def test_alias_resolution_fy_to_cy(self):
        result = parse_student_id("231FY02010")
        assert result["branch_code"] == "CY"

    def test_all_branch_codes_valid(self):
        """Every code in BRANCH_CODES should be parseable."""
        for code in BRANCH_CODES:
            sid = f"241{code}01001"
            result = parse_student_id(sid)
            assert result["branch_code"] == code

    def test_empty_string_raises(self):
        with pytest.raises(ValueError, match="non-empty string"):
            parse_student_id("")

    def test_none_raises(self):
        with pytest.raises(ValueError, match="non-empty string"):
            parse_student_id(None)

    def test_too_short_raises(self):
        with pytest.raises(ValueError, match="expected 10 characters"):
            parse_student_id("241FA")

    def test_too_long_raises(self):
        with pytest.raises(ValueError, match="expected 10 characters"):
            parse_student_id("241FA180010000")

    def test_invalid_pattern_raises(self):
        with pytest.raises(ValueError, match="does not match pattern"):
            parse_student_id("ABCDEFGHIJ")

    def test_unknown_branch_code_raises(self):
        with pytest.raises(ValueError, match="Unknown branch code"):
            parse_student_id("241ZZ01001")

    def test_study_year_zero_raises(self):
        """Year 0 is invalid (must be 1-4)."""
        with pytest.raises(ValueError, match="does not match pattern"):
            parse_student_id("240CS01001")

    def test_lowercase_converted(self):
        """Input should be case-insensitive."""
        result = parse_student_id("241fa18001")
        assert result["branch_code"] == "AI"
        assert result["raw"] == "241FA18001"

    def test_whitespace_stripped(self):
        result = parse_student_id("  241FA18001  ")
        assert result["raw"] == "241FA18001"


# ═══════════════════════════════════════════════════════════════════════════════
#  Timetable XLSX parser
# ═══════════════════════════════════════════════════════════════════════════════


class TestTimetableXlsxParser:
    """Tests for pipe-delimited timetable XLSX parser."""

    def _make_xlsx(self, grid_data: list[list[str]]) -> bytes:
        """Create a minimal XLSX in memory with the given grid."""
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        for r_idx, row in enumerate(grid_data, start=1):
            for c_idx, val in enumerate(row, start=1):
                ws.cell(row=r_idx, column=c_idx, value=val)

        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def test_basic_timetable_parse(self):
        from app.services.timetable.timetable_v2 import parse_timetable_xlsx_v2

        grid = [
            # Header row: Period | Mon | Tue | Wed | Thu | Fri | Sat
            [
                "Period",
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
            ],
            # Period 1
            [
                "1",
                "CS101 | Dr. Smith | 301 | L",
                "MA201 | Dr. Jones | 302 | L",
                "",
                "CS101 | Dr. Smith | 301 | T",
                "",
                "",
            ],
            # Period 2
            [
                "2",
                "MA201 | Dr. Jones | 302 | L",
                "",
                "",
                "",
                "CS101 | Dr. Smith | LAB1 | P",
                "",
            ],
        ]

        xlsx = self._make_xlsx(grid)
        slots, _warnings, _errors = parse_timetable_xlsx_v2(
            xlsx, "AI", 2, "A", date(2026, 1, 1)
        )

        assert len(slots) >= 3  # At least 3 non-empty cells parsed
        assert all(s["department_code"] == "AI" for s in slots)
        assert all(s["year"] == 2 for s in slots)
        assert all(s["section"] == "A" for s in slots)

        # Check a specific slot
        mon_p1 = [s for s in slots if s["day_of_week"] == 1 and s["period_number"] == 1]
        assert len(mon_p1) == 1
        assert mon_p1[0]["subject_code"] == "CS101"
        assert mon_p1[0]["faculty_name"] == "Dr. Smith"
        assert mon_p1[0]["room"] == "301"
        assert mon_p1[0]["session_type"] == "L"

    def test_empty_cells_skipped(self):
        from app.services.timetable.timetable_v2 import parse_timetable_xlsx_v2

        grid = [
            ["Period", "Monday", "Tuesday"],
            ["1", "", ""],
            ["2", "BREAK", "LUNCH"],
        ]
        xlsx = self._make_xlsx(grid)
        slots, _, _ = parse_timetable_xlsx_v2(xlsx, "CS", 1, "B", date(2026, 1, 1))
        assert len(slots) == 0

    def test_session_type_defaults_to_l(self):
        from app.services.timetable.timetable_v2 import parse_timetable_xlsx_v2

        grid = [
            ["Period", "Monday"],
            ["1", "CS101 | Dr. X | R101"],  # No type specified
        ]
        xlsx = self._make_xlsx(grid)
        slots, _, _ = parse_timetable_xlsx_v2(xlsx, "CS", 1, "A", date(2026, 1, 1))
        assert len(slots) == 1
        assert slots[0]["session_type"] == "L"

    def test_practical_session_type(self):
        from app.services.timetable.timetable_v2 import parse_timetable_xlsx_v2

        grid = [
            ["Period", "Monday"],
            ["3", "LAB101 | Prof. Y | LAB1 | P"],
        ]
        xlsx = self._make_xlsx(grid)
        slots, _, _ = parse_timetable_xlsx_v2(xlsx, "EC", 3, "C", date(2026, 1, 1))
        assert len(slots) == 1
        assert slots[0]["session_type"] == "P"

    def test_period_times_mapping(self):
        """Verify all 8 periods have valid time mappings."""
        assert len(PERIOD_TIMES) == 8
        for p in range(1, 9):
            assert p in PERIOD_TIMES
            start, end = PERIOD_TIMES[p]
            assert start < end


# ═══════════════════════════════════════════════════════════════════════════════
#  Session Generator
# ═══════════════════════════════════════════════════════════════════════════════


class TestSessionGenerator:
    """Tests for session auto-generation logic."""

    @pytest.mark.asyncio
    async def test_sundays_skipped(self):
        """Sessions should not be generated for Sundays."""
        from app.services.timetable.timetable_v2 import generate_sessions_for_range

        # Mock database session
        db = AsyncMock()
        db.commit = AsyncMock()

        # Holiday query returns empty
        holiday_result = MagicMock()
        holiday_result.mappings.return_value.all.return_value = []

        # Timetable slots query returns empty (no slots)
        slots_result = MagicMock()
        slots_result.mappings.return_value.all.return_value = []

        db.execute = AsyncMock(side_effect=[holiday_result, slots_result])

        # Test a week that includes Sunday (2026-03-15 is a Sunday)
        # March 15, 2026 is a Sunday
        sunday = date(2026, 3, 15)
        result = await generate_sessions_for_range(db, sunday, sunday)

        # Sunday should be entirely skipped — 0 days processed
        sessions_created, _days_skipped, days_processed = result
        assert sessions_created == 0
        assert days_processed == 0

    @pytest.mark.asyncio
    async def test_holidays_skipped(self):
        """Sessions should not be generated on holiday dates."""
        from app.services.timetable.timetable_v2 import generate_sessions_for_range

        db = AsyncMock()
        db.commit = AsyncMock()

        # Monday March 16, 2026
        test_date = date(2026, 3, 16)

        # Holiday query returns this date as a holiday
        holiday_result = MagicMock()
        holiday_result.mappings.return_value.all.return_value = [
            {"holiday_date": test_date, "name": "Holi"}
        ]

        db.execute = AsyncMock(return_value=holiday_result)

        result = await generate_sessions_for_range(db, test_date, test_date)
        sessions_created, days_skipped, days_processed = result

        assert sessions_created == 0
        assert days_processed == 0
        assert len(days_skipped) == 1
        assert "Holi" in days_skipped[0]

    @pytest.mark.asyncio
    async def test_weekdays_processed(self):
        """Regular weekdays with no holidays should be processed."""
        from app.services.timetable.timetable_v2 import generate_sessions_for_range

        db = AsyncMock()
        db.commit = AsyncMock()

        # Monday March 16, 2026
        test_date = date(2026, 3, 16)
        assert test_date.weekday() == 0  # Monday

        # No holidays
        holiday_result = MagicMock()
        holiday_result.mappings.return_value.all.return_value = []

        # No timetable slots (so no sessions created, but day is processed)
        slots_result = MagicMock()
        slots_result.mappings.return_value.all.return_value = []

        db.execute = AsyncMock(side_effect=[holiday_result, slots_result])

        result = await generate_sessions_for_range(db, test_date, test_date)
        sessions_created, days_skipped, days_processed = result

        assert days_processed == 1
        assert sessions_created == 0
        assert len(days_skipped) == 0

    @pytest.mark.asyncio
    async def test_full_week_sun_skipped(self):
        """Processing Mon-Sun: 6 days processed, Sunday skipped."""
        from app.services.timetable.timetable_v2 import generate_sessions_for_range

        db = AsyncMock()
        db.commit = AsyncMock()

        # Mon March 16, 2026 to Sun March 22, 2026
        from_d = date(2026, 3, 16)
        to_d = date(2026, 3, 22)

        # No holidays
        holiday_result = MagicMock()
        holiday_result.mappings.return_value.all.return_value = []

        # No slots (empty timetable)
        slots_result = MagicMock()
        slots_result.mappings.return_value.all.return_value = []

        # Each weekday calls: slots query
        call_count = 0

        async def mock_execute(query, params=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return holiday_result
            return slots_result

        db.execute = mock_execute

        result = await generate_sessions_for_range(db, from_d, to_d)
        sessions_created, days_skipped, days_processed = result

        assert days_processed == 6  # Mon-Sat
        assert sessions_created == 0
        assert len(days_skipped) == 0


# ═══════════════════════════════════════════════════════════════════════════════
#  Student import XLSX parser
# ═══════════════════════════════════════════════════════════════════════════════


class TestStudentImportParser:
    """Tests for student XLSX import parsing."""

    def _make_student_xlsx(self, headers: list[str], rows: list[list]) -> bytes:
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        for c, h in enumerate(headers, start=1):
            ws.cell(row=1, column=c, value=h)
        for r_idx, row in enumerate(rows, start=2):
            for c_idx, val in enumerate(row, start=1):
                ws.cell(row=r_idx, column=c_idx, value=val)
        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def test_valid_student_parse(self):
        from app.services.enrollment.students_v2 import parse_student_import_xlsx

        xlsx = self._make_student_xlsx(
            [
                "student_id",
                "name",
                "email",
                "phone",
                "dob",
                "section",
                "enrollment_date",
                "is_lateral_entry",
                "guardian_name",
                "guardian_phone",
                "guardian_email",
                "guardian_relationship",
                "guardian_language",
            ],
            [
                [
                    "241FA18001",
                    "Ravi Kumar",
                    "ravi@vfstr.ac.in",
                    "9876543210",
                    "2005-06-15",
                    "A",
                    "2024-08-01",
                    "No",
                    "Suresh Kumar",
                    "9876543211",
                    "suresh@email.com",
                    "father",
                    "te",
                ],
            ],
        )

        rows, errors = parse_student_import_xlsx(xlsx)
        assert len(rows) == 1
        assert len(errors) == 0
        assert rows[0]["student_id"] == "241FA18001"
        assert rows[0]["name"] == "Ravi Kumar"
        assert rows[0]["branch_code"] == "AI"
        assert rows[0]["study_year"] == 1
        assert "guardian" in rows[0]
        assert rows[0]["guardian"]["name"] == "Suresh Kumar"
        assert rows[0]["guardian"]["preferred_language"] == "te"

    def test_invalid_student_id(self):
        from app.services.enrollment.students_v2 import parse_student_import_xlsx

        xlsx = self._make_student_xlsx(
            ["student_id", "name"],
            [["INVALID", "Test Student"]],
        )

        rows, errors = parse_student_import_xlsx(xlsx)
        assert len(rows) == 0
        assert len(errors) == 1
        assert "INVALID" in errors[0]["student_id"]

    def test_missing_name_error(self):
        from app.services.enrollment.students_v2 import parse_student_import_xlsx

        xlsx = self._make_student_xlsx(
            ["student_id", "name"],
            [["241FA18001", None]],
        )

        rows, errors = parse_student_import_xlsx(xlsx)
        assert len(rows) == 0
        assert len(errors) == 1
        assert "Missing name" in errors[0]["reason"]

    def test_multiple_students(self):
        from app.services.enrollment.students_v2 import parse_student_import_xlsx

        xlsx = self._make_student_xlsx(
            ["student_id", "name"],
            [
                ["241FA18001", "Student A"],
                ["241CS04023", "Student B"],
                ["232EC01100", "Student C"],
            ],
        )

        rows, errors = parse_student_import_xlsx(xlsx)
        assert len(rows) == 3
        assert len(errors) == 0


# ═══════════════════════════════════════════════════════════════════════════════
#  Constants validation
# ═══════════════════════════════════════════════════════════════════════════════


class TestConstants:
    """Validate constants and mappings."""

    def test_branch_codes_complete(self):
        assert len(BRANCH_CODES) == 18

    def test_all_branches_have_school(self):
        for code, info in BRANCH_CODES.items():
            assert "name" in info, f"Branch {code} missing 'name'"
            assert "school" in info, f"Branch {code} missing 'school'"

    def test_period_times_contiguous(self):
        """Periods should cover 08:15-16:05 with breaks."""
        first_start = PERIOD_TIMES[1][0]
        last_end = PERIOD_TIMES[8][1]
        assert first_start == "08:15"
        assert last_end == "16:05"

    def test_no_period_overlap(self):
        """No two adjacent periods should overlap."""
        for p in range(1, 8):
            end_current = PERIOD_TIMES[p][1]
            start_next = PERIOD_TIMES[p + 1][0]
            assert (
                end_current <= start_next
            ), f"Period {p} end ({end_current}) > Period {p+1} start ({start_next})"

    def test_aliases_resolve_to_valid_codes(self):
        for alias, target in BRANCH_CODE_ALIASES.items():
            assert (
                target in BRANCH_CODES
            ), f"Alias {alias} → {target} not in BRANCH_CODES"
