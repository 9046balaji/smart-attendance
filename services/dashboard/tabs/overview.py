"""
SmartClass v2.1 — Overview dashboard tab.

Real-time metrics, today's schedule timeline, live activity feed,
attendance rate summary, and recent alerts.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytz
import streamlit as st

from api_client import get_api
from utils import format_datetime, format_time, relative_time

IST = pytz.timezone("Asia/Kolkata")
PERIOD_LABELS = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII"}


def render():
    """Render the Overview tab."""
    st.header("📊 Today's Overview")

    api = get_api()

    # ── Key metrics ──────────────────────────────────────────────────────
    stats = api.get("/api/v1/dashboard/stats")

    if stats:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("🟢 Students Present", stats.get("present_today", 0))
        c2.metric("📨 Events Today", stats.get("total_events_today", 0))
        c3.metric("📅 Sessions Today", stats.get("sessions_today", 0))
        c4.metric("📡 Active Devices", stats.get("active_devices", 0))
    else:
        st.info("Could not fetch dashboard statistics.")
        return

    st.markdown("---")

    # ── Today's schedule timeline ────────────────────────────────────────
    _render_schedule_timeline(api)

    st.markdown("---")

    # ── Two-column: Activity feed + Attendance rate ──────────────────────
    col_feed, col_rate = st.columns(2)

    with col_feed:
        st.subheader("🔔 Live Activity Feed")
        _render_activity_feed(stats)

    with col_rate:
        st.subheader("📈 Attendance Rate")
        _render_attendance_rate(api)

    # ── Recent alerts ────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("⚠️ Recent Alerts")
    _render_alerts(api)


# ── Private helpers ──────────────────────────────────────────────────────────

def _render_schedule_timeline(api):
    """Horizontal timeline of today's periods with colour-coded status."""
    st.subheader("🕐 Today's Schedule")
    schedule = api.get("/api/v1/timetable/today")

    periods = []
    if schedule and isinstance(schedule, dict):
        periods = schedule.get("periods", [])
    elif isinstance(schedule, list):
        periods = schedule

    if not periods:
        st.info("No schedule for today (weekend or no timetable loaded).")
        return

    now = datetime.now(tz=IST)
    cols = st.columns(min(len(periods), 8))

    for i, period in enumerate(periods):
        if i >= len(cols):
            break
        start_str = period.get("start_time", "")
        end_str = period.get("end_time", "")

        # Determine status
        session_status = period.get("session_status", "")
        if session_status == "ended":
            emoji, bg = "✅", "#c6efce"
        elif session_status == "active":
            emoji, bg = "🔵", "#b3d4fc"
        else:
            emoji, bg = "⬜", "#f0f0f0"

        label = PERIOD_LABELS.get(period.get("period", i + 1), str(i + 1))
        subj = period.get("subject", period.get("subject_code", ""))

        with cols[i]:
            st.markdown(
                f'<div style="background:{bg};padding:8px;border-radius:6px;text-align:center;'
                f'margin-bottom:4px">'
                f"<b>P{label}</b><br>{emoji}<br>"
                f'<small>{subj}</small><br>'
                f'<small style="color:#666">{start_str}–{end_str}</small></div>',
                unsafe_allow_html=True,
            )


def _render_activity_feed(stats: dict):
    """Show latest attendance events as a compact feed."""
    recent = stats.get("recent_events", [])
    if not recent:
        st.info("No events recorded today yet.")
        return

    for evt in recent[:10]:
        time_str = format_time(evt.get("created_at"))
        name = evt.get("student_name", evt.get("student_id", "?"))
        room = evt.get("room_id", "")
        st.markdown(f"**{time_str}** — {name} detected in {room}")


def _render_attendance_rate(api):
    """Show today / week / month attendance percentage bars."""
    rates = api.get("/api/v1/stats/attendance-rates")
    if not rates:
        st.info("Rate data not available.")
        return

    for label, key in [("Today", "today"), ("This Week", "week"), ("This Month", "month")]:
        pct = rates.get(key, 0.0)
        bar_filled = int(pct / 10)
        bar_empty = 10 - bar_filled
        st.markdown(f"**{label}:** {'█' * bar_filled}{'░' * bar_empty} **{pct:.1f}%**")


def _render_alerts(api):
    """Show device and attendance alerts."""
    # Device alerts — check for offline devices
    devices = api.get("/api/v1/devices")
    if devices:
        for d in devices:
            last = d.get("last_seen")
            if last:
                rel = relative_time(last)
                if "min" in rel or "h" in rel or "d" in rel:
                    st.warning(f"⚠️ **{d.get('device_id', '?')}** offline — last seen {rel}")
    else:
        st.info("No alerts at this time.")
