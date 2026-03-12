"""
SmartClass v2.1 — Override dashboard tab (enhanced).

Redesigned with:
  - Date-based session selector with human-readable labels
  - Session attendance list with status + confidence
  - Student autocomplete search
  - Override reason field
  - Toast feedback on success
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from api_client import get_api
from utils import format_datetime, format_time, status_badge


def render():
    """Render the Override tab."""
    st.header("✏️ Attendance Override")
    st.caption("Mark a student present or absent if the camera missed them.")

    api = get_api()

    # ── Step 1: Select date & session ────────────────────────────────────
    st.subheader("1. Select Session")

    sc1, sc2 = st.columns([1, 3])
    selected_date = sc1.date_input("Date", value=date.today(), key="ov_date")

    sessions = api.get("/api/v1/sessions", {"date": str(selected_date)}) or []

    if not sessions:
        st.info("No sessions found for this date. Create one in the Sessions tab first.")
        return

    # Build human-readable labels
    session_labels: list[str] = []
    for s in sessions:
        period = s.get("period", "")
        time_start = format_time(s.get("started_at"))
        time_end = format_time(s.get("ended_at"))
        subject = s.get("subject", s.get("subject_name", "—"))
        room = s.get("room_id", "—")
        cls = s.get("class_id", "")
        label = f"{subject} — {room} — {cls}"
        if period:
            label = f"Period {period} ({time_start}–{time_end}) — {label}"
        elif time_start:
            label = f"({time_start}–{time_end}) — {label}"
        session_labels.append(label)

    selected_idx = sc2.selectbox(
        "Session",
        range(len(session_labels)),
        format_func=lambda i: session_labels[i],
        key="ov_sess_sel",
    )
    session = sessions[selected_idx]
    session_id = session["id"]

    st.markdown("---")

    # ── Step 2: Show session attendance ──────────────────────────────────
    st.subheader("2. Session Attendance")
    attendance = api.get(f"/api/v1/sessions/{session_id}/attendance")

    student_options: dict[str, str] = {}
    if attendance:
        rows = []
        for a in attendance:
            sid = a.get("student_id", "")
            sname = a.get("student_name", "")
            status = a.get("status", "—")
            conf = a.get("confidence")
            rows.append({
                "Reg No": sid,
                "Name": sname,
                "Status": status_badge(status),
                "Confidence": f"{conf:.3f}" if conf else "—",
            })
            student_options[f"{sid} — {sname}"] = sid

        if rows:
            present = sum(1 for a in attendance if a.get("status") in ("present", "override"))
            total = len(attendance)
            st.write(f"**{present}/{total}** students present")
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True, height=300)
    else:
        # Fallback: allow manual student search
        st.info("Attendance data not available for this session. Enter student ID below.")

    st.markdown("---")

    # ── Step 3: Override form ────────────────────────────────────────────
    st.subheader("3. Apply Override")

    with st.form("override_form"):
        if student_options:
            selected_label = st.selectbox(
                "Student",
                list(student_options.keys()),
                key="ov_student_sel",
            )
            ov_student = student_options.get(selected_label, "")
        else:
            ov_student = st.text_input("Student ID", placeholder="e.g. 241FA18002", key="ov_stu_id")

        ov_status = st.radio("New Status", ["present", "absent"], horizontal=True, key="ov_status")
        ov_reason = st.text_input("Reason for override", max_chars=200, key="ov_reason",
                                  placeholder="e.g. Late arrival — entered class at 8:25")

        submitted = st.form_submit_button("Submit Override", use_container_width=True, type="primary")

        if submitted:
            if not ov_student:
                st.warning("Please select or enter a student.")
            else:
                result = api.post("/api/v1/attendance/override", json={
                    "student_id": ov_student,
                    "session_id": session_id,
                    "status": ov_status,
                    "reason": ov_reason or None,
                })
                if result:
                    st.success(
                        f"✅ Override applied: **{ov_student}** → **{ov_status}** "
                        f"(marked at {format_datetime(result.get('marked_at'))})"
                    )
                    st.balloons()
