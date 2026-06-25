"""Report generation endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..models import get_db
from ..report import generate_report

router = APIRouter(prefix="/reports", tags=["Reports"])


class ReportRequest(BaseModel):
    report_type: str  # daily_attendance, subject_wise_summary, monthly_report, defaulter_report, od_report, condonation_report
    section: str
    date_range: dict  # { "start": "YYYY-MM-DD", "end": "YYYY-MM-DD" }
    output_format: str = "json"  # json, csv, xlsx
    subject_code: str = None


@router.post("/")
def generate(data: ReportRequest, db: Session = Depends(get_db)):
    try:
        report = generate_report(
            db,
            report_type=data.report_type,
            section=data.section,
            date_range=data.date_range,
            output_format=data.output_format,
            subject_code=data.subject_code,
        )

        if data.output_format == "csv":
            csv_content = report.pop("csv_content", "")
            return Response(
                content=csv_content,
                media_type="text/csv",
                headers={
                    "Content-Disposition": f'attachment; filename="{data.report_type}.csv"'
                },
            )
        elif data.output_format == "xlsx":
            xlsx_bytes = report.pop("xlsx_bytes", b"")
            return Response(
                content=xlsx_bytes,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={
                    "Content-Disposition": f'attachment; filename="{data.report_type}.xlsx"'
                },
            )
        else:
            return report
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
