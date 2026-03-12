"""
SmartClass v2.1 — Audit log dashboard tab (Doc 10).

Filterable audit-log viewer with user/action/date filters, and CSV export.
Visible to superadmin only.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from api_client import get_api
from utils import format_datetime


def render():
    """Render the Audit Log tab."""
    st.header("📜 Audit Log")

    api = get_api()

    # ── Filters ──────────────────────────────────────────────────────────
    fc1, fc2, fc3, fc4 = st.columns(4)
    date_from = fc1.date_input("From", value=date.today() - timedelta(days=7), key="audit_from")
    date_to = fc2.date_input("To", value=date.today(), key="audit_to")
    user_filter = fc3.text_input("Username", placeholder="All users", key="audit_user")
    action_filter = fc4.selectbox(
        "Action",
        ["All", "login", "logout", "override", "import", "session_create",
         "session_end", "user_create", "role_change", "password_reset"],
        key="audit_action",
    )

    params: dict = {
        "from_date": str(date_from),
        "to_date": str(date_to),
        "limit": 500,
    }
    if user_filter:
        params["username"] = user_filter
    if action_filter != "All":
        params["action"] = action_filter

    # ── Fetch data ───────────────────────────────────────────────────────
    logs = api.get("/api/v1/audit", params)

    if logs is None:
        st.info("Audit log API not available yet.")
        return

    if not logs:
        st.info("No audit events match the current filters.")
        return

    # ── Display ──────────────────────────────────────────────────────────
    df = pd.DataFrame(logs)

    # Format timestamp
    if "created_at" in df.columns:
        df["Timestamp (IST)"] = df["created_at"].apply(format_datetime)

    display_cols = ["Timestamp (IST)", "username", "action", "target", "details", "ip_address"]
    display_cols = [c for c in display_cols if c in df.columns]

    st.write(f"**{len(df)} events** found")
    st.dataframe(df[display_cols], use_container_width=True, hide_index=True, height=500)

    # ── CSV export ───────────────────────────────────────────────────────
    st.markdown("---")
    csv_bytes = df[display_cols].to_csv(index=False).encode("utf-8")
    st.download_button(
        "📥 Download CSV",
        data=csv_bytes,
        file_name=f"audit_log_{date_from}_{date_to}.csv",
        mime="text/csv",
        use_container_width=True,
    )
