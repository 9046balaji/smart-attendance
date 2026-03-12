"""
SmartClass Admin Dashboard — Streamlit Frontend

Connects to the FastAPI central server to display real-time attendance,
manage sessions, apply manual overrides, and download XLSX reports.
"""

import os
from datetime import date, datetime, timedelta

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="SmartClass Attendance",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ── Helpers ──────────────────────────────────────────────────────────────────

def api_get(path: str, params: dict | None = None):
    try:
        r = requests.get(f"{API_URL}{path}", params=params, timeout=10)
        r.raise_for_status()
        return r.json()
    except requests.ConnectionError:
        st.error(f"Cannot connect to API at {API_URL}. Is the server running?")
        return None
    except Exception as e:
        st.error(f"API error: {e}")
        return None


def api_post(path: str, json_body: dict):
    try:
        r = requests.post(f"{API_URL}{path}", json=json_body, timeout=10)
        r.raise_for_status()
        return r.json()
    except requests.ConnectionError:
        st.error(f"Cannot connect to API at {API_URL}.")
        return None
    except requests.HTTPError as e:
        st.error(f"API error {e.response.status_code}: {e.response.text}")
        return None


# ── Sidebar Filters ──────────────────────────────────────────────────────────

st.sidebar.title("SmartClass")
st.sidebar.markdown("---")
st.sidebar.subheader("Filters")

date_from = st.sidebar.date_input("From Date", value=date.today())
date_to = st.sidebar.date_input("To Date", value=date.today())
room_filter = st.sidebar.text_input("Room ID", placeholder="e.g. A101")
student_filter = st.sidebar.text_input("Student ID / Name", placeholder="Search…")

st.sidebar.markdown("---")
if st.sidebar.button("Refresh Data", use_container_width=True):
    st.rerun()


# ── Tabs ─────────────────────────────────────────────────────────────────────

tab_overview, tab_attendance, tab_sessions, tab_override, tab_devices = st.tabs(
    ["📊 Overview", "📋 Attendance", "📅 Sessions", "✏️ Override", "📡 Devices"]
)

# ═════════════════════════════════════════════════════════════════════════════
#  Tab 1 — Overview
# ═════════════════════════════════════════════════════════════════════════════

with tab_overview:
    st.header("Today's Overview")

    stats = api_get("/api/v1/dashboard/stats")

    if stats:
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("🟢 Students Present", stats["present_today"])
        col2.metric("📨 Events Today", stats["total_events_today"])
        col3.metric("📅 Sessions Today", stats["sessions_today"])
        col4.metric("📡 Active Devices", stats["active_devices"])

        st.markdown("---")
        st.subheader("Recent Attendance Events")

        if stats["recent_events"]:
            df = pd.DataFrame(stats["recent_events"])
            display_cols = ["created_at", "student_name", "student_id",
                          "room_id", "confidence", "device_id"]
            display_cols = [c for c in display_cols if c in df.columns]
            st.dataframe(
                df[display_cols],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "created_at": st.column_config.DatetimeColumn("Time", format="HH:mm:ss"),
                    "confidence": st.column_config.NumberColumn("Confidence", format="%.3f"),
                },
            )
        else:
            st.info("No events recorded today yet.")


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 2 — Attendance Events
# ═════════════════════════════════════════════════════════════════════════════

with tab_attendance:
    st.header("Attendance Events")

    params: dict = {
        "date_from": str(date_from),
        "date_to": str(date_to),
        "limit": 500,
    }
    if room_filter:
        params["room_id"] = room_filter
    if student_filter:
        params["student_id"] = student_filter

    events = api_get("/api/v1/attendance/events", params)

    if events is not None:
        if events:
            df = pd.DataFrame(events)
            st.write(f"**{len(df)} events** found")

            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "created_at": st.column_config.DatetimeColumn("Timestamp"),
                    "confidence": st.column_config.NumberColumn("Confidence", format="%.4f"),
                },
            )

            # ── XLSX Download ────────────────────────────────────────
            st.markdown("---")
            report_params = {"date_from": str(date_from), "date_to": str(date_to)}
            if room_filter:
                report_params["room_id"] = room_filter

            try:
                resp = requests.get(
                    f"{API_URL}/api/v1/attendance/report",
                    params=report_params,
                    timeout=30,
                )
                if resp.status_code == 200:
                    st.download_button(
                        "⬇ Download XLSX Report",
                        data=resp.content,
                        file_name=f"attendance_{date_from}_{date_to}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                    )
            except Exception:
                st.warning("Could not generate report. Check API connection.")
        else:
            st.info("No events match the current filters.")


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 3 — Sessions
# ═════════════════════════════════════════════════════════════════════════════

with tab_sessions:
    st.header("Class Sessions")

    sess_params = {}
    if room_filter:
        sess_params["room_id"] = room_filter

    sessions = api_get("/api/v1/sessions", sess_params)

    if sessions is not None:
        if sessions:
            df = pd.DataFrame(sessions)
            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "started_at": st.column_config.DatetimeColumn("Started"),
                    "ended_at": st.column_config.DatetimeColumn("Ended"),
                    "event_count": st.column_config.NumberColumn("Events"),
                },
            )
        else:
            st.info("No sessions found.")

    st.markdown("---")
    st.subheader("Create New Session")
    with st.form("new_session"):
        c1, c2, c3 = st.columns(3)
        new_room = c1.text_input("Room ID", value="A101")
        new_class = c2.text_input("Class ID", value="CSE-A")
        new_subject = c3.text_input("Subject", value="")
        submitted = st.form_submit_button("Create Session", use_container_width=True)
        if submitted and new_room and new_class:
            result = api_post("/api/v1/sessions", {
                "room_id": new_room,
                "class_id": new_class,
                "subject": new_subject or None,
            })
            if result:
                st.success(f"Session created: {result['id']}")
                st.rerun()


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 4 — Manual Override
# ═════════════════════════════════════════════════════════════════════════════

with tab_override:
    st.header("Manual Attendance Override")
    st.caption("Use this to mark a student present or absent if the camera missed them.")

    # Student search
    search_q = st.text_input("Search student by name or ID")
    if search_q:
        students = api_get("/api/v1/students", {"search": search_q, "limit": 20})
        if students:
            student_df = pd.DataFrame(students)
            st.dataframe(student_df[["id", "name"]], hide_index=True, use_container_width=True)

    st.markdown("---")

    with st.form("override_form"):
        c1, c2, c3 = st.columns(3)
        ov_student = c1.text_input("Student ID", placeholder="LFW-0001")
        ov_session = c2.text_input("Session UUID", placeholder="paste session id")
        ov_status = c3.selectbox("Status", ["present", "absent"])
        ov_submit = st.form_submit_button("Apply Override", use_container_width=True)

        if ov_submit and ov_student and ov_session:
            result = api_post("/api/v1/attendance/override", {
                "student_id": ov_student,
                "session_id": ov_session,
                "status": ov_status,
            })
            if result:
                st.success(
                    f"Override applied: {ov_student} → **{ov_status}** "
                    f"(marked at {result['marked_at']})"
                )


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 5 — Edge Devices
# ═════════════════════════════════════════════════════════════════════════════

with tab_devices:
    st.header("Edge Devices")

    devices = api_get("/api/v1/devices")

    if devices is not None:
        if devices:
            df = pd.DataFrame(devices)

            # Compute status based on last_seen
            now = datetime.utcnow()
            for i, row in df.iterrows():
                if row.get("last_seen"):
                    try:
                        seen = datetime.fromisoformat(str(row["last_seen"]).replace("Z", "+00:00"))
                        delta = (now - seen.replace(tzinfo=None)).total_seconds()
                        df.at[i, "status"] = "🟢 Online" if delta < 300 else "🔴 Offline"
                    except Exception:
                        df.at[i, "status"] = "⚪ Unknown"
                else:
                    df.at[i, "status"] = "⚪ Never seen"

            st.dataframe(
                df[["device_id", "room_id", "building", "floor", "last_seen", "status"]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "last_seen": st.column_config.DatetimeColumn("Last Seen"),
                },
            )
        else:
            st.info("No edge devices registered yet. Devices register automatically when they send their first event.")
