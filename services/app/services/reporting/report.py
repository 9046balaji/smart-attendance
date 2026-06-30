"""XLSX attendance report generators.

generate_xlsx           — existing flat event-per-row report
generate_summary_report — university-format subject-wise attendance matrix
"""

import io
from datetime import datetime
from typing import TYPE_CHECKING

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

if TYPE_CHECKING:
    from app.services.attendance.summary import AttendanceSummaryData


def generate_xlsx(rows: list[dict], title: str = "Attendance Report") -> bytes:
    """Build a styled XLSX workbook in-memory and return bytes."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"

    # ── Title row ────────────────────────────────────────────────────────
    ws.merge_cells("A1:I1")
    ws["A1"] = f"SmartClass — {title}  |  Generated {datetime.now():%Y-%m-%d %H:%M}"
    ws["A1"].font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor="1F4E79")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 30

    # ── Header row ───────────────────────────────────────────────────────
    headers = [
        "Date",
        "Time",
        "Student ID",
        "Student Name",
        "Room",
        "Session",
        "Confidence",
        "Device",
        "Status",
    ]
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="2E75B6")
    thin_border = Border(
        bottom=Side(style="thin", color="999999"),
        right=Side(style="thin", color="DDDDDD"),
    )

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=2, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        cell.border = thin_border

    # ── Data rows ────────────────────────────────────────────────────────
    green_fill = PatternFill("solid", fgColor="C6EFCE")
    PatternFill("solid", fgColor="FFC7CE")

    for r_idx, row in enumerate(rows, 3):
        created = row.get("created_at")
        if isinstance(created, str):
            created = datetime.fromisoformat(created)

        ws.cell(
            row=r_idx, column=1, value=created.strftime("%Y-%m-%d") if created else ""
        )
        ws.cell(
            row=r_idx, column=2, value=created.strftime("%H:%M:%S") if created else ""
        )
        ws.cell(row=r_idx, column=3, value=row.get("student_id", ""))
        ws.cell(row=r_idx, column=4, value=row.get("student_name", ""))
        ws.cell(row=r_idx, column=5, value=row.get("room_id", ""))
        ws.cell(row=r_idx, column=6, value=row.get("session_id", ""))

        conf_cell = ws.cell(
            row=r_idx, column=7, value=round(row.get("confidence") or 0, 4)
        )
        conf_cell.number_format = "0.0000"

        ws.cell(row=r_idx, column=8, value=row.get("device_id", ""))

        status_cell = ws.cell(row=r_idx, column=9, value="Present")
        status_cell.fill = green_fill
        status_cell.font = Font(color="006100")

        for c in range(1, 10):
            ws.cell(row=r_idx, column=c).border = thin_border

    # ── Column widths ────────────────────────────────────────────────────
    widths = [12, 10, 14, 22, 10, 30, 12, 16, 10]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(row=2, column=i).column_letter].width = w

    # ── Auto-filter ──────────────────────────────────────────────────────
    ws.auto_filter.ref = f"A2:I{len(rows) + 2}"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ═══════════════════════════════════════════════════════════════════════════════
#  University-Format Summary Report (Doc 09)
# ═══════════════════════════════════════════════════════════════════════════════

_INT_TO_ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI"}

# -- Reusable styles ----------------------------------------------------------

_TITLE_FONT = Font(name="Calibri", size=14, bold=True)
_TITLE_ALIGN = Alignment(horizontal="center", vertical="center")

_DEPT_FONT = Font(name="Calibri", size=12, bold=True)
_RANGE_FONT = Font(name="Calibri", size=11, bold=True)
_SECTION_FONT = Font(name="Calibri", size=11, bold=True)

_HDR_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
_HDR_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
_HDR_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)

_THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)

_GREEN_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
_YELLOW_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
_RED_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")

_DATA_ALIGN_CENTER = Alignment(horizontal="center", vertical="center")
_DATA_ALIGN_LEFT = Alignment(horizontal="left", vertical="center")
_SUMMARY_FONT = Font(name="Calibri", size=10, bold=True)
_ALERT_FONT = Font(name="Calibri", size=10, bold=True, color="9C0006")


def generate_summary_report(
    summary_data: "AttendanceSummaryData",
    institution_name: str = "VIGNAN'S FOUNDATION FOR SCIENCE, TECHNOLOGY AND RESEARCH :: Vadlamudi",
) -> bytes:
    """Generate a university-format XLSX attendance summary report.

    The output matches the VFSTR AIML Attendance Report layout:
    college header → department → date range → section label → header rows →
    student x subject matrix with attended/conducted → total % with color coding →
    section average → below-75% count row.

    Returns raw bytes of the .xlsx file.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance Summary"

    dept = summary_data.department
    year = summary_data.year
    section = summary_data.section
    subjects = summary_data.subjects
    students = summary_data.students

    year_roman = _INT_TO_ROMAN.get(year, str(year))
    num_subjects = len(subjects)
    # Columns: SL | REGD.NO | NAME | <subjects…> | TOTAL %
    last_col_idx = 3 + num_subjects + 1  # 1-indexed
    last_col_letter = get_column_letter(last_col_idx)

    # ── Row 1: College name ──────────────────────────────────────────────
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col_idx)
    cell = ws.cell(row=1, column=1, value=institution_name)
    cell.font = _TITLE_FONT
    cell.alignment = _TITLE_ALIGN
    ws.row_dimensions[1].height = 28

    # ── Row 2: Department ────────────────────────────────────────────────
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=last_col_idx)
    cell = ws.cell(row=2, column=1, value=f"Department of CSE ({dept})")
    cell.font = _DEPT_FONT
    cell.alignment = _TITLE_ALIGN

    # ── Row 3: Date range ────────────────────────────────────────────────
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=last_col_idx)
    cell = ws.cell(
        row=3,
        column=1,
        value=f"Attendance Report (from: {summary_data.from_date} to: {summary_data.to_date})",
    )
    cell.font = _RANGE_FONT
    cell.alignment = _TITLE_ALIGN

    # ── Row 4: Empty spacer ──────────────────────────────────────────────

    # ── Row 5: Section label ─────────────────────────────────────────────
    ws.merge_cells(start_row=5, start_column=1, end_row=5, end_column=last_col_idx)
    cell = ws.cell(row=5, column=1, value=f"Section: {year_roman} {dept}-{section}")
    cell.font = _SECTION_FONT
    cell.alignment = Alignment(horizontal="left")

    # ── Row 6: Empty spacer ──────────────────────────────────────────────

    # ── Rows 7-9: Three-row header ──────────────────────────────────────
    HEADER_ROW1 = 7
    HEADER_ROW2 = 8
    HEADER_ROW3 = 9

    # Fixed columns (merged across 3 rows)
    for col_idx, label in [(1, "SL"), (2, "REGD.NO"), (3, "NAME")]:
        ws.merge_cells(
            start_row=HEADER_ROW1,
            start_column=col_idx,
            end_row=HEADER_ROW3,
            end_column=col_idx,
        )
        cell = ws.cell(row=HEADER_ROW1, column=col_idx, value=label)
        cell.font = _HDR_FONT
        cell.fill = _HDR_FILL
        cell.alignment = _HDR_ALIGN
        cell.border = _THIN_BORDER
        # Fill the merged area border
        for r in range(HEADER_ROW2, HEADER_ROW3 + 1):
            c = ws.cell(row=r, column=col_idx)
            c.fill = _HDR_FILL
            c.border = _THIN_BORDER

    # Subject columns (3 sub-rows: code, name, Att/Cnd)
    for si, subj in enumerate(subjects):
        col = 4 + si
        cell1 = ws.cell(row=HEADER_ROW1, column=col, value=subj.code or "N/A")
        cell1.font = _HDR_FONT
        cell1.fill = _HDR_FILL
        cell1.alignment = _HDR_ALIGN
        cell1.border = _THIN_BORDER

        cell2 = ws.cell(row=HEADER_ROW2, column=col, value=f"({subj.name})")
        cell2.font = Font(name="Calibri", size=9, bold=True, color="FFFFFF")
        cell2.fill = _HDR_FILL
        cell2.alignment = _HDR_ALIGN
        cell2.border = _THIN_BORDER

        cell3 = ws.cell(row=HEADER_ROW3, column=col, value="Att/Cnd")
        cell3.font = Font(name="Calibri", size=9, bold=True, color="FFFFFF")
        cell3.fill = _HDR_FILL
        cell3.alignment = _HDR_ALIGN
        cell3.border = _THIN_BORDER

    # TOTAL % column (merged across 3 rows)
    total_col = last_col_idx
    ws.merge_cells(
        start_row=HEADER_ROW1,
        start_column=total_col,
        end_row=HEADER_ROW3,
        end_column=total_col,
    )
    cell = ws.cell(row=HEADER_ROW1, column=total_col, value="TOTAL %")
    cell.font = _HDR_FONT
    cell.fill = _HDR_FILL
    cell.alignment = _HDR_ALIGN
    cell.border = _THIN_BORDER
    for r in range(HEADER_ROW2, HEADER_ROW3 + 1):
        c = ws.cell(row=r, column=total_col)
        c.fill = _HDR_FILL
        c.border = _THIN_BORDER

    # ── Data rows ────────────────────────────────────────────────────────
    DATA_START = 10
    for idx, student in enumerate(students):
        row_num = DATA_START + idx
        sl_cell = ws.cell(row=row_num, column=1, value=idx + 1)
        sl_cell.alignment = _DATA_ALIGN_CENTER
        sl_cell.border = _THIN_BORDER

        id_cell = ws.cell(row=row_num, column=2, value=student.id)
        id_cell.alignment = _DATA_ALIGN_LEFT
        id_cell.border = _THIN_BORDER

        name_cell = ws.cell(row=row_num, column=3, value=student.name)
        name_cell.alignment = _DATA_ALIGN_LEFT
        name_cell.border = _THIN_BORDER

        for si, subj in enumerate(subjects):
            col = 4 + si
            sa = student.subjects.get(subj.code)
            if sa:
                value = f"{sa.attended}/{sa.conducted}"
                pct = sa.percentage
            else:
                value = "0/0"
                pct = 0.0

            cell = ws.cell(row=row_num, column=col, value=value)
            cell.alignment = _DATA_ALIGN_CENTER
            cell.border = _THIN_BORDER
            cell.fill = _pct_fill(pct)

        # TOTAL % column
        total_cell = ws.cell(
            row=row_num, column=total_col, value=f"{student.total_percentage:.1f}%"
        )
        total_cell.alignment = _DATA_ALIGN_CENTER
        total_cell.border = _THIN_BORDER
        total_cell.fill = _pct_fill(student.total_percentage)
        total_cell.font = Font(
            name="Calibri",
            size=10,
            bold=student.total_percentage < 75.0,
            color="9C0006" if student.total_percentage < 75.0 else "000000",
        )

    # ── Summary row ──────────────────────────────────────────────────────
    summary_row = DATA_START + len(students) + 1

    ws.cell(row=summary_row, column=1).border = _THIN_BORDER
    ws.cell(row=summary_row, column=2).border = _THIN_BORDER

    avg_label = ws.cell(row=summary_row, column=3, value="Section Average")
    avg_label.font = _SUMMARY_FONT
    avg_label.alignment = _DATA_ALIGN_LEFT
    avg_label.border = _THIN_BORDER

    for si, subj in enumerate(subjects):
        col = 4 + si
        # Compute average for this subject
        pcts = [
            s.subjects[subj.code].percentage
            for s in students
            if subj.code in s.subjects and s.subjects[subj.code].conducted > 0
        ]
        avg = round(sum(pcts) / len(pcts), 1) if pcts else 0.0
        cell = ws.cell(row=summary_row, column=col, value=f"{avg:.1f}%")
        cell.font = _SUMMARY_FONT
        cell.alignment = _DATA_ALIGN_CENTER
        cell.border = _THIN_BORDER

    total_avg = ws.cell(
        row=summary_row,
        column=total_col,
        value=f"{summary_data.section_average:.1f}%",
    )
    total_avg.font = _SUMMARY_FONT
    total_avg.alignment = _DATA_ALIGN_CENTER
    total_avg.border = _THIN_BORDER

    # ── Below-75% alert row ──────────────────────────────────────────────
    alert_row = summary_row + 1
    ws.merge_cells(start_row=alert_row, start_column=1, end_row=alert_row, end_column=3)
    alert_cell = ws.cell(
        row=alert_row,
        column=1,
        value=f"Students below 75% threshold: {summary_data.below_75_count}",
    )
    alert_cell.font = _ALERT_FONT
    alert_cell.fill = _RED_FILL
    alert_cell.border = _THIN_BORDER

    # Per-subject below-75 counts
    for si, subj in enumerate(subjects):
        col = 4 + si
        count_below = sum(
            1
            for s in students
            if subj.code in s.subjects and s.subjects[subj.code].percentage < 75.0
        )
        cell = ws.cell(row=alert_row, column=col, value=str(count_below))
        cell.font = _ALERT_FONT
        cell.alignment = _DATA_ALIGN_CENTER
        cell.border = _THIN_BORDER
        if count_below > 0:
            cell.fill = _RED_FILL

    total_alert = ws.cell(
        row=alert_row,
        column=total_col,
        value=str(summary_data.below_75_count),
    )
    total_alert.font = _ALERT_FONT
    total_alert.alignment = _DATA_ALIGN_CENTER
    total_alert.border = _THIN_BORDER
    total_alert.fill = _RED_FILL

    # ── Column widths ────────────────────────────────────────────────────
    ws.column_dimensions["A"].width = 5  # SL
    ws.column_dimensions["B"].width = 16  # REGD.NO
    ws.column_dimensions["C"].width = 28  # NAME
    for si in range(num_subjects):
        col_letter = get_column_letter(4 + si)
        ws.column_dimensions[col_letter].width = 12
    ws.column_dimensions[last_col_letter].width = 10  # TOTAL %

    # ── Freeze panes ─────────────────────────────────────────────────────
    ws.freeze_panes = "D10"

    # ── Write to buffer ──────────────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pct_fill(pct: float) -> PatternFill:
    """Return conditional fill color based on attendance percentage."""
    if pct < 75.0:
        return _RED_FILL
    if pct < 85.0:
        return _YELLOW_FILL
    return _GREEN_FILL
