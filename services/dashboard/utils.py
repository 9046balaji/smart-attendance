"""
SmartClass v2.1 — Dashboard utility functions.

Provides:
    - Date/time formatting helpers (UTC → IST)
    - Attendance percentage colour coding
    - Cascading filter component (department → year → section)
    - Pagination widget
    - Relative time strings ("3 min ago")
"""

from __future__ import annotations

from datetime import datetime

import pytz
import streamlit as st
from config import TIMEZONE, DATETIME_FORMAT, DATE_FORMAT, TIME_FORMAT

IST = pytz.timezone(TIMEZONE)


# ── Date / Time Formatting ───────────────────────────────────────────────────

def format_datetime(dt_str: str | None, fmt: str = DATETIME_FORMAT) -> str:
    """Convert an ISO-8601 UTC string to IST formatted string."""
    if not dt_str:
        return ""
    try:
        dt = datetime.fromisoformat(str(dt_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=pytz.UTC)
        return dt.astimezone(IST).strftime(fmt)
    except (ValueError, TypeError):
        return str(dt_str)


def format_date(dt_str: str | None) -> str:
    return format_datetime(dt_str, DATE_FORMAT)


def format_time(dt_str: str | None) -> str:
    return format_datetime(dt_str, TIME_FORMAT)


def relative_time(dt_str: str | None) -> str:
    """Return a human-friendly relative time like '3 min ago'."""
    if not dt_str:
        return "—"
    try:
        dt = datetime.fromisoformat(str(dt_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=pytz.UTC)
        delta = datetime.now(tz=pytz.UTC) - dt
        secs = int(delta.total_seconds())
        if secs < 0:
            return "just now"
        if secs < 60:
            return f"{secs}s ago"
        if secs < 3600:
            return f"{secs // 60} min ago"
        if secs < 86400:
            return f"{secs // 3600}h ago"
        return f"{secs // 86400}d ago"
    except (ValueError, TypeError):
        return str(dt_str)


# ── Colour Helpers ───────────────────────────────────────────────────────────

def color_pct(val) -> str:
    """Return a CSS style string based on an attendance percentage value."""
    try:
        text = str(val)
        if "(" in text:
            text = text.split("(")[1].rstrip("%)").strip()
        else:
            text = text.rstrip("%").strip()
        v = float(text)
    except (ValueError, AttributeError, IndexError):
        return ""
    if v < 75:
        return "background-color: #FFC7CE; color: #9C0006; font-weight: bold"
    if v < 85:
        return "background-color: #FFEB9C; color: #9C6500"
    return "background-color: #C6EFCE; color: #006100"


def status_badge(status: str) -> str:
    """Render a status string with emoji prefix."""
    mapping = {
        "present": "✅ Present",
        "absent": "❌ Absent",
        "override": "✏️ Override",
        "active": "🟢 Active",
        "ended": "☑️ Ended",
        "pending": "⏳ Pending",
    }
    return mapping.get(status, status)


# ── Cascading Filters ────────────────────────────────────────────────────────

def cascading_filters(api_client, key_prefix: str = "cf") -> tuple[str, int, str]:
    """
    Render department → year → section cascade.

    Returns (department, year, section).
    """
    c1, c2, c3 = st.columns(3)

    # Level 1 — Department
    departments = api_client.get("/api/v1/filters/departments") or [
        "AIML", "CSE", "IOT", "DS", "ECE", "EEE", "MECH", "CIVIL",
    ]
    dept = c1.selectbox("Department", departments, key=f"{key_prefix}_dept")

    # Level 2 — Year (filtered by department)
    years = api_client.get("/api/v1/filters/years", {"dept": dept}) or [2, 3, 4]
    year = c2.selectbox("Year", years, key=f"{key_prefix}_year")

    # Level 3 — Section (filtered by department + year)
    sections = api_client.get(
        "/api/v1/filters/sections", {"dept": dept, "year": year}
    ) or list("ABCDEFG")
    section = c3.selectbox("Section", sections, key=f"{key_prefix}_sec")

    return dept, year, section


# ── Pagination Widget ────────────────────────────────────────────────────────

def paginate(endpoint: str, api_client, params: dict, page_size: int = 50, key: str = "pg"):
    """
    Fetch a page of data and show prev/next navigation.

    Expects the API to return ``{"items": [...], "total": N, "page": N, "total_pages": N}``.
    If the API returns a plain list instead, displays it without pagination controls.
    """
    page_key = f"{key}_{endpoint}_page"
    if page_key not in st.session_state:
        st.session_state[page_key] = 1

    current = st.session_state[page_key]
    data = api_client.get(endpoint, {**params, "page": current, "page_size": page_size})
    if data is None:
        return []

    # Support both envelope and plain-list responses
    if isinstance(data, dict) and "items" in data:
        items = data["items"]
        total_pages = data.get("total_pages", 1)
        total = data.get("total", len(items))

        cols = st.columns([1, 3, 1])
        with cols[0]:
            if st.button("← Previous", disabled=(current <= 1), key=f"{page_key}_prev"):
                st.session_state[page_key] -= 1
                st.rerun()
        with cols[1]:
            st.markdown(
                f"<center>Page {current} of {total_pages} ({total} records)</center>",
                unsafe_allow_html=True,
            )
        with cols[2]:
            if st.button("Next →", disabled=(current >= total_pages), key=f"{page_key}_next"):
                st.session_state[page_key] += 1
                st.rerun()
        return items

    # Plain list fallback
    return data if isinstance(data, list) else []
