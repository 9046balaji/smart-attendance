"""
SmartClass v2.1 — Sessions management dashboard tab.

Displays active/past sessions with IST timestamps and a form to create new sessions.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from api_client import get_api
from utils import format_datetime


def render():
    """Render the Sessions tab."""
    st.header("📅 Class Sessions")

    api = get_api()

    # ── Filters ──────────────────────────────────────────────────────────
    fc1, fc2 = st.columns([2, 4])
    room_filter = fc1.text_input("Room ID", placeholder="e.g. A101", key="sess_room")

    sess_params: dict = {}
    if room_filter:
        sess_params["room_id"] = room_filter

    sessions = api.get("/api/v1/sessions", sess_params)

    if sessions is not None:
        if sessions:
            df = pd.DataFrame(sessions)
            # Format timestamps to IST
            for col in ("started_at", "ended_at"):
                if col in df.columns:
                    df[col + "_fmt"] = df[col].apply(format_datetime)

            display_cols = [
                c for c in [
                    "id", "room_id", "class_id", "subject",
                    "started_at_fmt", "ended_at_fmt", "event_count",
                ]
                if c in df.columns
            ]
            rename = {"started_at_fmt": "Started (IST)", "ended_at_fmt": "Ended (IST)"}
            st.dataframe(
                df[display_cols].rename(columns=rename),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No sessions found.")

    st.markdown("---")

    # ── Create new session ───────────────────────────────────────────────
    st.subheader("Create New Session")
    with st.form("new_session"):
        c1, c2, c3 = st.columns(3)
        new_room = c1.text_input("Room ID", value="A101")
        new_class = c2.text_input("Class ID", value="CSE-A")
        new_subject = c3.text_input("Subject", value="")
        submitted = st.form_submit_button("Create Session", use_container_width=True)
        if submitted and new_room and new_class:
            result = api.post("/api/v1/sessions", json={
                "room_id": new_room,
                "class_id": new_class,
                "subject": new_subject or None,
            })
            if result:
                st.success(f"✅ Session created: {result['id']}")
                st.rerun()
