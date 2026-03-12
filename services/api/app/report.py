"""XLSX attendance report generator."""

import io
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side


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
        "Date", "Time", "Student ID", "Student Name", "Room",
        "Session", "Confidence", "Device", "Status",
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
    red_fill = PatternFill("solid", fgColor="FFC7CE")

    for r_idx, row in enumerate(rows, 3):
        created = row.get("created_at")
        if isinstance(created, str):
            created = datetime.fromisoformat(created)

        ws.cell(row=r_idx, column=1, value=created.strftime("%Y-%m-%d") if created else "")
        ws.cell(row=r_idx, column=2, value=created.strftime("%H:%M:%S") if created else "")
        ws.cell(row=r_idx, column=3, value=row.get("student_id", ""))
        ws.cell(row=r_idx, column=4, value=row.get("student_name", ""))
        ws.cell(row=r_idx, column=5, value=row.get("room_id", ""))
        ws.cell(row=r_idx, column=6, value=row.get("session_id", ""))

        conf_cell = ws.cell(row=r_idx, column=7, value=round(row.get("confidence") or 0, 4))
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
