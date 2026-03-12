"""
SmartClass v2.1 — Attendance events dashboard tab.

Displays filterable attendance event log with IST timestamps,
XLSX download, and pagination.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from api_client import get_api
from utils import format_datetime


def render():
    """Render the Attendance tab."""
    st.header("📋 Attendance Events")

    api = get_api()

    # ── Filters ──────────────────────────────────────────────────────────
    fc1, fc2, fc3, fc4 = st.columns([2, 2, 2, 2])
    date_from = fc1.date_input("From Date", value=date.today(), key="att_from")
    date_to = fc2.date_input("To Date", value=date.today(), key="att_to")
    room_filter = fc3.text_input("Room ID", placeholder="e.g. A101", key="att_room")
    student_filter = fc4.text_input("Student ID / Name", placeholder="Search…", key="att_stu")

    params: dict = {
        "date_from": str(date_from),
        "date_to": str(date_to),
        "limit": 500,
    }
    if room_filter:
        params["room_id"] = room_filter
    if student_filter:
        params["student_id"] = student_filter

    events = api.get("/api/v1/attendance/events", params)

    if events is None:
        return

    if not events:
        st.info("No events match the current filters.")
        return

    df = pd.DataFrame(events)
    st.write(f"**{len(df)} events** found")

    # Convert timestamps to IST
    if "created_at" in df.columns:
        df["Time (IST)"] = df["created_at"].apply(format_datetime)

    display_cols = ["Time (IST)", "student_name", "student_id", "room_id", "confidence", "device_id"]
    display_cols = [c for c in display_cols if c in df.columns]

    st.dataframe(
        df[display_cols],
        use_container_width=True,
        hide_index=True,
        column_config={
            "confidence": st.column_config.NumberColumn("Confidence", format="%.4f"),
        },
    )

    # ── XLSX Download ────────────────────────────────────────────────────
    st.markdown("---")
    report_params = {"date_from": str(date_from), "date_to": str(date_to)}
    if room_filter:
        report_params["room_id"] = room_filter

    with st.spinner("Preparing report…"):
        content = api.download("/api/v1/attendance/report", params=report_params)
    if content:
        st.download_button(
            "⬇ Download XLSX Report",
            data=content,
            file_name=f"attendance_{date_from}_{date_to}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
