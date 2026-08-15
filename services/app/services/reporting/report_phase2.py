"""
Phase 2 — XLSX Report Generation using openpyxl.

Generates university-format reports with VFSTR letterhead, color coding,
and multi-sheet workbooks for section attendance, defaulters, faculty load,
and semester summaries.

All functions return bytes (in-memory workbook). No files stored on disk.
"""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from typing import Any

from app.models.schemas_phase2 import (
    DefaulterRecord,
    ExamEligibilityResponse,
    StudentSectionRow,
)
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# ── Styles ───────────────────────────────────────────────────────────────────

_THIN = Side(style="thin")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

_HEADER_FONT = Font(name="Calibri", bold=True, size=11, color="FFFFFF")
_HEADER_FILL = PatternFill(start_color="1A237E", end_color="1A237E", fill_type="solid")

_TITLE_FONT = Font(name="Calibri", bold=True, size=14)
_SUBTITLE_FONT = Font(name="Calibri", bold=True, size=11)

_RED_FILL = PatternFill(start_color="FF4444", end_color="FF4444", fill_type="solid")
_ORANGE_FILL = PatternFill(start_color="FF9800", end_color="FF9800", fill_type="solid")
_GREEN_FILL = PatternFill(start_color="4CAF50", end_color="4CAF50", fill_type="solid")
_WHITE_FONT = Font(name="Calibri", color="FFFFFF", bold=True)

_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)

INT_TO_ROMAN = {
    1: "I",
    2: "II",
    3: "III",
    4: "IV",
    5: "V",
    6: "VI",
    7: "VII",
    8: "VIII",
}


def _pct_fill(pct: Decimal) -> tuple[PatternFill | None, Font | None]:
    """Return fill + font based on percentage value."""
    if pct < Decimal("75"):
        return _RED_FILL, _WHITE_FONT
    elif pct < Decimal("85"):
        return _ORANGE_FILL, _WHITE_FONT
    elif pct >= Decimal("85"):
        return _GREEN_FILL, _WHITE_FONT
    return None, None


def _write_vfstr_header(
    ws,
    max_col: int,
    dept_code: str,
    year: int | None,
    section: str | None,
    semester: int | None,
    from_date: date | None = None,
    to_date: date | None = None,
    title: str = "",
) -> int:
    """Write the VFSTR college header block. Returns the next available row."""
    row = 1
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
    cell = ws.cell(
        row=row,
        column=1,
        value="VIGNAN'S FOUNDATION FOR SCIENCE, TECHNOLOGY & RESEARCH",
    )
    cell.font = _TITLE_FONT
    cell.alignment = _CENTER
    row += 1

    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
    cell = ws.cell(row=row, column=1, value="(Deemed to be University)")
    cell.font = _SUBTITLE_FONT
    cell.alignment = _CENTER
    row += 1

    if title:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
        cell = ws.cell(row=row, column=1, value=title)
        cell.font = _SUBTITLE_FONT
        cell.alignment = _CENTER
        row += 1

    info_parts = [f"Department: {dept_code}"]
    if year is not None:
        info_parts.append(f"Year: {INT_TO_ROMAN.get(year, str(year))}")
    if section:
        info_parts.append(f"Section: {section}")
    if semester is not None:
        info_parts.append(f"Semester: {semester}")
    if from_date and to_date:
        info_parts.append(f"Period: {from_date} to {to_date}")

    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
    cell = ws.cell(row=row, column=1, value="  |  ".join(info_parts))
    cell.font = Font(name="Calibri", size=10)
    cell.alignment = _CENTER
    row += 1

    # Empty row
    row += 1
    return row


def _apply_cell_style(cell, fill=None, font=None, border=True, align=None):
    """Apply styling to a cell."""
    if fill:
        cell.fill = fill
    if font:
        cell.font = font
    if border:
        cell.border = _BORDER
    if align:
        cell.alignment = align


def _auto_width(ws, min_width: int = 8, max_width: int = 30):
    """Auto-fit column widths based on content."""
    for col_cells in ws.columns:
        max_len = min_width
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            if cell.value is not None:
                max_len = max(max_len, min(len(str(cell.value)) + 2, max_width))
        ws.column_dimensions[col_letter].width = max_len


def _to_bytes(wb: Workbook) -> bytes:
    """Save workbook to in-memory bytes."""
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


# ═══════════════════════════════════════════════════════════════════════════════
#  Section Attendance Report (Multi-sheet)
# ═══════════════════════════════════════════════════════════════════════════════


def generate_section_attendance_report(
    students: list[StudentSectionRow],
    department_code: str,
    year: int,
    section: str,
    semester: int,
    from_date: date | None = None,
    to_date: date | None = None,
) -> bytes:
    """Generate multi-sheet XLSX: Summary, L-Attendance, T-Attendance, P-Attendance, Defaulter List."""
    wb = Workbook()

    # Collect unique subjects
    all_subjects = []
    seen_codes = set()
    for stu in students:
        for s in stu.subjects:
            if s.subject_code not in seen_codes:
                all_subjects.append((s.subject_code, s.subject_name))
                seen_codes.add(s.subject_code)
    all_subjects.sort()

    # ── Sheet 1: Summary ─────────────────────────────────────────────────
    ws_sum = wb.active
    ws_sum.title = "Summary"
    _write_summary_sheet(
        ws_sum,
        students,
        all_subjects,
        department_code,
        year,
        section,
        semester,
        from_date,
        to_date,
    )

    # ── Sheet 2: L-Attendance ────────────────────────────────────────────
    ws_l = wb.create_sheet("L-Attendance")
    _write_type_sheet(
        ws_l,
        students,
        all_subjects,
        "L",
        "Lecture",
        department_code,
        year,
        section,
        semester,
        from_date,
        to_date,
    )

    # ── Sheet 3: T-Attendance ────────────────────────────────────────────
    ws_t = wb.create_sheet("T-Attendance")
    _write_type_sheet(
        ws_t,
        students,
        all_subjects,
        "T",
        "Tutorial",
        department_code,
        year,
        section,
        semester,
        from_date,
        to_date,
    )

    # ── Sheet 4: P-Attendance ────────────────────────────────────────────
    ws_p = wb.create_sheet("P-Attendance")
    _write_type_sheet(
        ws_p,
        students,
        all_subjects,
        "P",
        "Practical",
        department_code,
        year,
        section,
        semester,
        from_date,
        to_date,
    )

    # ── Sheet 5: Defaulter List ──────────────────────────────────────────
    ws_def = wb.create_sheet("Defaulter List")
    defaulters = [s for s in students if s.overall_percentage < Decimal("75")]
    _write_defaulter_summary_sheet(
        ws_def,
        defaulters,
        all_subjects,
        department_code,
        year,
        section,
        semester,
        from_date,
        to_date,
    )

    return _to_bytes(wb)


def _write_summary_sheet(
    ws, students, all_subjects, dept, year, section, semester, from_date, to_date
):
    """Summary sheet: student x subject overall %."""
    # Headers: S.No, Student ID, Student Name, [Subject_L%, Subject_T%, Subject_P%, Subject_Overall%], Overall%
    headers = ["S.No", "Student ID", "Student Name"]
    for code, _name in all_subjects:
        headers.extend([f"{code}_L%", f"{code}_T%", f"{code}_P%", f"{code}_Overall%"])
    headers.append("Overall%")

    max_col = len(headers)
    start_row = _write_vfstr_header(
        ws,
        max_col,
        dept,
        year,
        section,
        semester,
        from_date,
        to_date,
        "Attendance Summary Report",
    )

    # Write header row
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=c, value=h)
        _apply_cell_style(cell, fill=_HEADER_FILL, font=_HEADER_FONT, align=_CENTER)

    # Write data
    for i, stu in enumerate(students, 1):
        row = start_row + i
        ws.cell(row=row, column=1, value=i).border = _BORDER
        ws.cell(row=row, column=2, value=stu.student_id).border = _BORDER
        ws.cell(row=row, column=3, value=stu.student_name).border = _BORDER

        col = 4
        subj_map = {s.subject_code: s for s in stu.subjects}
        for code, _ in all_subjects:
            s = subj_map.get(code)
            if s:
                for val in [
                    s.lecture.percentage,
                    s.tutorial.percentage,
                    s.practical.percentage,
                    s.effective_percentage,
                ]:
                    cell = ws.cell(row=row, column=col, value=float(val))
                    fill, font = _pct_fill(val)
                    _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)
                    col += 1
            else:
                for _ in range(4):
                    cell = ws.cell(row=row, column=col, value="N/A")
                    cell.border = _BORDER
                    cell.alignment = _CENTER
                    col += 1

        # Overall
        cell = ws.cell(row=row, column=col, value=float(stu.overall_percentage))
        fill, font = _pct_fill(stu.overall_percentage)
        _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)

    _auto_width(ws)


def _write_type_sheet(
    ws,
    students,
    all_subjects,
    type_code,
    type_name,
    dept,
    year,
    section,
    semester,
    from_date,
    to_date,
):
    """Single session-type sheet: student x subject percentage for L, T, or P."""
    headers = ["S.No", "Student ID", "Student Name"]
    for code, _name in all_subjects:
        headers.append(f"{code}_%")
    headers.append(f"Overall {type_name}%")

    max_col = len(headers)
    start_row = _write_vfstr_header(
        ws,
        max_col,
        dept,
        year,
        section,
        semester,
        from_date,
        to_date,
        f"{type_name} Attendance Report",
    )

    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=c, value=h)
        _apply_cell_style(cell, fill=_HEADER_FILL, font=_HEADER_FONT, align=_CENTER)

    for i, stu in enumerate(students, 1):
        row = start_row + i
        ws.cell(row=row, column=1, value=i).border = _BORDER
        ws.cell(row=row, column=2, value=stu.student_id).border = _BORDER
        ws.cell(row=row, column=3, value=stu.student_name).border = _BORDER

        col = 4
        subj_map = {s.subject_code: s for s in stu.subjects}
        type_totals = []
        type_attended = []

        for code, _ in all_subjects:
            s = subj_map.get(code)
            if s:
                breakdown = getattr(
                    s, {"L": "lecture", "T": "tutorial", "P": "practical"}[type_code]
                )
                pct = breakdown.percentage
                type_totals.append(breakdown.total)
                type_attended.append(breakdown.attended)
            else:
                pct = Decimal("0.00")

            cell = ws.cell(row=row, column=col, value=float(pct))
            fill, font = _pct_fill(pct)
            _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)
            col += 1

        # Overall for this type
        tt = sum(type_totals)
        ta = sum(type_attended)
        overall = Decimal(ta * 100) / Decimal(tt) if tt > 0 else Decimal("0.00")
        overall = overall.quantize(Decimal("0.01"))
        cell = ws.cell(row=row, column=col, value=float(overall))
        fill, font = _pct_fill(overall)
        _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)

    _auto_width(ws)


def _write_defaulter_summary_sheet(
    ws, defaulters, all_subjects, dept, year, section, semester, from_date, to_date
):
    """Defaulter sheet within the section report."""
    headers = ["S.No", "Student ID", "Student Name"]
    for code, _name in all_subjects:
        headers.append(f"{code}_%")
    headers.append("Overall%")

    max_col = len(headers)
    start_row = _write_vfstr_header(
        ws,
        max_col,
        dept,
        year,
        section,
        semester,
        from_date,
        to_date,
        "Defaulter List (Below 75%)",
    )

    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=c, value=h)
        _apply_cell_style(cell, fill=_HEADER_FILL, font=_HEADER_FONT, align=_CENTER)

    if not defaulters:
        ws.cell(row=start_row + 1, column=1, value="No defaulters found")
        return

    for i, stu in enumerate(defaulters, 1):
        row = start_row + i
        ws.cell(row=row, column=1, value=i).border = _BORDER
        ws.cell(row=row, column=2, value=stu.student_id).border = _BORDER
        ws.cell(row=row, column=3, value=stu.student_name).border = _BORDER

        col = 4
        subj_map = {s.subject_code: s for s in stu.subjects}
        for code, _ in all_subjects:
            s = subj_map.get(code)
            pct = s.effective_percentage if s else Decimal("0.00")
            cell = ws.cell(row=row, column=col, value=float(pct))
            fill, font = _pct_fill(pct)
            _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)
            col += 1

        cell = ws.cell(row=row, column=col, value=float(stu.overall_percentage))
        fill, font = _pct_fill(stu.overall_percentage)
        _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)

    _auto_width(ws)


# ═══════════════════════════════════════════════════════════════════════════════
#  Defaulter List Report (Standalone)
# ═══════════════════════════════════════════════════════════════════════════════


def generate_defaulter_report(
    barred: list[DefaulterRecord],
    at_risk: list[DefaulterRecord],
    department_code: str,
    year: int | None = None,
    section: str | None = None,
    semester: int | None = None,
) -> bytes:
    """Single-sheet XLSX with VFSTR letterhead, barred + at-risk sections."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Defaulter List"

    # Build subject list from all defaulters
    all_subj_codes = []
    seen = set()
    for d in barred + at_risk:
        for s in d.subjects:
            if s.subject_code not in seen:
                all_subj_codes.append((s.subject_code, s.subject_name))
                seen.add(s.subject_code)
    all_subj_codes.sort()

    headers = ["S.No", "Student ID", "Name", "Section"]
    for code, _name in all_subj_codes:
        headers.append(f"{code} %")
    headers.append("Overall%")

    max_col = len(headers)
    start_row = _write_vfstr_header(
        ws,
        max_col,
        department_code,
        year,
        section,
        semester,
        title="Attendance Defaulter List",
    )

    def _write_section_header(ws, row, label, max_col):
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
        cell = ws.cell(row=row, column=1, value=label)
        cell.font = Font(name="Calibri", bold=True, size=12, color="FFFFFF")
        cell.fill = PatternFill(
            start_color="D32F2F", end_color="D32F2F", fill_type="solid"
        )
        cell.alignment = _CENTER
        return row + 1

    def _write_headers(ws, row, headers):
        for c, h in enumerate(headers, 1):
            cell = ws.cell(row=row, column=c, value=h)
            _apply_cell_style(cell, fill=_HEADER_FILL, font=_HEADER_FONT, align=_CENTER)
        return row + 1

    def _write_records(ws, row, records, all_subj_codes):
        for i, d in enumerate(records, 1):
            ws.cell(row=row, column=1, value=i).border = _BORDER
            ws.cell(row=row, column=2, value=d.student_id).border = _BORDER
            ws.cell(row=row, column=3, value=d.student_name).border = _BORDER
            ws.cell(row=row, column=4, value=d.section).border = _BORDER

            col = 5
            subj_map = {s.subject_code: s for s in d.subjects}
            for code, _ in all_subj_codes:
                s = subj_map.get(code)
                pct = s.percentage if s else Decimal("0.00")
                cell = ws.cell(row=row, column=col, value=float(pct))
                fill, font = _pct_fill(pct)
                _apply_cell_style(
                    cell, fill=fill, font=font if fill else None, align=_CENTER
                )
                col += 1

            cell = ws.cell(row=row, column=col, value=float(d.overall_percentage))
            fill, font = _pct_fill(d.overall_percentage)
            _apply_cell_style(
                cell, fill=fill, font=font if fill else None, align=_CENTER
            )
            row += 1
        return row

    # BARRED section
    row = _write_section_header(ws, start_row, "BARRED (Below 75%)", max_col)
    row = _write_headers(ws, row, headers)
    if barred:
        row = _write_records(ws, row, barred, all_subj_codes)
    else:
        ws.cell(row=row, column=1, value="None")
        row += 1

    row += 1  # spacer

    # AT RISK section
    at_risk_fill = PatternFill(
        start_color="FF9800", end_color="FF9800", fill_type="solid"
    )
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max_col)
    cell = ws.cell(row=row, column=1, value="AT RISK (75% - 85%)")
    cell.font = Font(name="Calibri", bold=True, size=12, color="FFFFFF")
    cell.fill = at_risk_fill
    cell.alignment = _CENTER
    row += 1

    row = _write_headers(ws, row, headers)
    if at_risk:
        row = _write_records(ws, row, at_risk, all_subj_codes)
    else:
        ws.cell(row=row, column=1, value="None")

    _auto_width(ws)
    return _to_bytes(wb)


# ═══════════════════════════════════════════════════════════════════════════════
#  Faculty Load Report
# ═══════════════════════════════════════════════════════════════════════════════


def generate_faculty_load_report(
    data: list[dict[str, Any]],
    department_code: str,
    semester: int,
    from_date: date | None = None,
    to_date: date | None = None,
) -> bytes:
    """Faculty load report: scheduled vs conducted per faculty/subject/section."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Faculty Load"

    headers = [
        "S.No",
        "Faculty Name",
        "Subject",
        "Section",
        "Total Scheduled",
        "Total Conducted",
        "% Conducted",
    ]
    max_col = len(headers)

    start_row = _write_vfstr_header(
        ws,
        max_col,
        department_code,
        None,
        None,
        semester,
        from_date,
        to_date,
        "Faculty Load Report",
    )

    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=c, value=h)
        _apply_cell_style(cell, fill=_HEADER_FILL, font=_HEADER_FONT, align=_CENTER)

    current_faculty = None
    sno = 0
    for item in data:
        row = start_row + sno + 1
        sno += 1

        # Group divider
        if item["faculty_name"] != current_faculty:
            current_faculty = item["faculty_name"]

        ws.cell(row=row, column=1, value=sno).border = _BORDER
        ws.cell(row=row, column=2, value=item["faculty_name"]).border = _BORDER
        ws.cell(row=row, column=3, value=item["subject"]).border = _BORDER
        ws.cell(row=row, column=4, value=item["section"]).border = _BORDER
        ws.cell(row=row, column=5, value=item["total_scheduled"]).border = _BORDER
        ws.cell(row=row, column=6, value=item["total_conducted"]).border = _BORDER

        pct = Decimal(str(item["pct_conducted"]))
        cell = ws.cell(row=row, column=7, value=float(pct))
        fill, font = _pct_fill(pct)
        _apply_cell_style(cell, fill=fill, font=font if fill else None, align=_CENTER)

    _auto_width(ws)
    return _to_bytes(wb)


# ═══════════════════════════════════════════════════════════════════════════════
#  Semester Summary Report (Multi-sheet, one per section)
# ═══════════════════════════════════════════════════════════════════════════════


def generate_semester_summary_report(
    sections_data: dict[str, list[StudentSectionRow]],
    department_code: str,
    semester: int,
) -> bytes:
    """Multi-sheet XLSX: one sheet per section. Exam-cell submission format."""
    wb = Workbook()
    first_sheet = True

    for label, students in sections_data.items():
        if first_sheet:
            ws = wb.active
            ws.title = label
            first_sheet = False
        else:
            ws = wb.create_sheet(label)

        # Collect subjects
        all_subjects = []
        seen = set()
        for stu in students:
            for s in stu.subjects:
                if s.subject_code not in seen:
                    all_subjects.append((s.subject_code, s.subject_name))
                    seen.add(s.subject_code)
        all_subjects.sort()

        headers = ["S.No", "Student ID", "Student Name"]
        for code, _name in all_subjects:
            headers.extend([f"{code}_L", f"{code}_T", f"{code}_P", f"{code}_%"])
        headers.append("Overall%")

        max_col = len(headers)
        # Parse year/section from label
        parts = label.replace("Year", "").split("-")
        yr = int(parts[0]) if parts[0].isdigit() else None
        sec = parts[1] if len(parts) > 1 else None

        start_row = _write_vfstr_header(
            ws,
            max_col,
            department_code,
            yr,
            sec,
            semester,
            title="Semester Summary — Exam Cell Format",
        )

        for c, h in enumerate(headers, 1):
            cell = ws.cell(row=start_row, column=c, value=h)
            _apply_cell_style(cell, fill=_HEADER_FILL, font=_HEADER_FONT, align=_CENTER)

        for i, stu in enumerate(students, 1):
            row = start_row + i
            ws.cell(row=row, column=1, value=i).border = _BORDER
            ws.cell(row=row, column=2, value=stu.student_id).border = _BORDER
            ws.cell(row=row, column=3, value=stu.student_name).border = _BORDER

            col = 4
            subj_map = {s.subject_code: s for s in stu.subjects}
            for code, _ in all_subjects:
                s = subj_map.get(code)
                if s:
                    for val in [
                        s.lecture.percentage,
                        s.tutorial.percentage,
                        s.practical.percentage,
                        s.effective_percentage,
                    ]:
                        cell = ws.cell(row=row, column=col, value=float(val))
                        fill, font = _pct_fill(val)
                        _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)
                        col += 1
                else:
                    for _ in range(4):
                        ws.cell(row=row, column=col, value="N/A").border = _BORDER
                        col += 1

            cell = ws.cell(row=row, column=col, value=float(stu.overall_percentage))
            fill, font = _pct_fill(stu.overall_percentage)
            _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)

        _auto_width(ws)

    if first_sheet:
        # No data — create empty sheet
        ws = wb.active
        ws.title = "No Data"
        ws.cell(row=1, column=1, value="No section data available")

    return _to_bytes(wb)


# ═══════════════════════════════════════════════════════════════════════════════
#  Exam Eligibility Report
# ═══════════════════════════════════════════════════════════════════════════════


def generate_exam_eligibility_report(data: ExamEligibilityResponse) -> bytes:
    """Per-student per-subject eligibility with color coding."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Exam Eligibility"

    # Collect subject columns
    all_subjects = []
    seen = set()
    for stu in data.students:
        for s in stu.subjects:
            if s.subject_code not in seen:
                all_subjects.append((s.subject_code, s.subject_name))
                seen.add(s.subject_code)
    all_subjects.sort()

    headers = ["S.No", "Student ID", "Student Name"]
    for code, _name in all_subjects:
        headers.extend([f"{code} %", f"{code} Status"])
    headers.append("Overall Status")
    max_col = len(headers)

    start_row = _write_vfstr_header(
        ws,
        max_col,
        data.department_code,
        data.year,
        data.section,
        data.semester,
        title="Exam Eligibility Report",
    )

    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=c, value=h)
        _apply_cell_style(cell, fill=_HEADER_FILL, font=_HEADER_FONT, align=_CENTER)

    status_fills = {
        "eligible": _GREEN_FILL,
        "conditional": _ORANGE_FILL,
        "barred": _RED_FILL,
    }

    for i, stu in enumerate(data.students, 1):
        row = start_row + i
        ws.cell(row=row, column=1, value=i).border = _BORDER
        ws.cell(row=row, column=2, value=stu.student_id).border = _BORDER
        ws.cell(row=row, column=3, value=stu.student_name).border = _BORDER

        col = 4
        subj_map = {s.subject_code: s for s in stu.subjects}
        for code, _ in all_subjects:
            s = subj_map.get(code)
            if s:
                cell = ws.cell(row=row, column=col, value=float(s.effective_percentage))
                fill, font = _pct_fill(s.effective_percentage)
                _apply_cell_style(cell, fill=fill, font=font, align=_CENTER)
                col += 1

                cell = ws.cell(row=row, column=col, value=s.status.value.upper())
                sfill = status_fills.get(s.status.value)
                _apply_cell_style(
                    cell, fill=sfill, font=_WHITE_FONT if sfill else None, align=_CENTER
                )
                col += 1
            else:
                ws.cell(row=row, column=col, value="N/A").border = _BORDER
                col += 1
                ws.cell(row=row, column=col, value="N/A").border = _BORDER
                col += 1

        # Overall status
        cell = ws.cell(row=row, column=col, value=stu.overall_status.value.upper())
        sfill = status_fills.get(stu.overall_status.value)
        _apply_cell_style(
            cell, fill=sfill, font=_WHITE_FONT if sfill else None, align=_CENTER
        )

    _auto_width(ws)
    return _to_bytes(wb)


def generate_defaulters_csv_bytes(defaulters: list[DefaulterRecord]) -> bytes:
    """
    Generate lightweight CSV format bytes for defaulter student records.
    """
    import csv
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Student Roll No", "Name", "Section", "Total Defaulter Subjects", "Overall Status"])
    for d in defaulters:
        writer.writerow([
            d.student_id,
            d.name,
            d.section_id or "",
            len(d.defaulter_subjects),
            d.overall_status.value.upper() if d.overall_status else "UNKNOWN"
        ])
    return output.getvalue().encode("utf-8")

