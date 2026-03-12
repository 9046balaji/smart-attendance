"""
SmartClass v2.1 — Dashboard Entry Point

Login gate -> RBAC sidebar navigation -> tab router.
All HTTP calls go through api_client.  All tabs are separate modules.
"""

from __future__ import annotations

import os

import streamlit as st
from streamlit_autorefresh import st_autorefresh

from config import (
    BRANDING,
    CUSTOM_CSS,
    REFRESH_DEFAULTS,
    ROLE_TABS,
    TAB_ICONS,
)
from api_client import get_api

# -- Lazy tab imports ----------------------------------------------------------
from tabs import (
    overview,
    attendance,
    sessions,
    override,
    students,
    timetable,
    summary,
    devices,
    users,
    audit,
)

TAB_RENDERERS = {
    "Overview": overview.render,
    "Attendance": attendance.render,
    "Sessions": sessions.render,
    "Override": override.render,
    "Students": students.render,
    "Timetable": timetable.render,
    "Summary": summary.render,
    "Devices": devices.render,
    "Users": users.render,
    "Audit Log": audit.render,
}

# -- Page config (must be first Streamlit call) --------------------------------

st.set_page_config(
    page_title=BRANDING["title"],
    page_icon=BRANDING["icon"],
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ==============================================================================
#  Login Gate
# ==============================================================================

def _show_login_page():
    """Render a centred login form."""
    st.markdown(
        f"<h1 style='text-align:center'>{BRANDING['icon']} {BRANDING['title']}</h1>"
        f"<p style='text-align:center;color:#666'>{BRANDING['subtitle']}</p>",
        unsafe_allow_html=True,
    )
    st.markdown("---")

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button(
                "Log In", use_container_width=True, type="primary"
            )

        if submitted:
            if not username or not password:
                st.warning("Enter both username and password.")
                return
            api = get_api()
            result = api.login(username, password)
            if result:
                st.rerun()


if not st.session_state.get("authenticated"):
    _show_login_page()
    st.stop()


# ==============================================================================
#  Sidebar (only shown when authenticated)
# ==============================================================================

role = st.session_state.get("role", "viewer")
display_name = st.session_state.get(
    "display_name", st.session_state.get("username", "")
)
visible_tabs = ROLE_TABS.get(role, ROLE_TABS["viewer"])

with st.sidebar:
    # -- Branding --------------------------------------------------------------
    logo_path = BRANDING.get("logo_path", "")
    if logo_path and os.path.exists(logo_path):
        st.image(logo_path, width=80)
    st.markdown(f"## {BRANDING['icon']} {BRANDING['title']}")
    st.caption(BRANDING["subtitle"])
    st.divider()

    # -- User info -------------------------------------------------------------
    st.markdown(f"**{display_name}**  \n`{role}`")
    st.divider()

    # -- Navigation ------------------------------------------------------------
    nav_options = [f"{TAB_ICONS.get(t, '')} {t}" for t in visible_tabs]
    selected_nav = st.radio(
        "Navigate", nav_options, key="nav_radio", label_visibility="collapsed"
    )
    selected_tab = selected_nav.split(" ", 1)[1] if " " in selected_nav else selected_nav

    st.divider()

    # -- Auto-refresh slider ---------------------------------------------------
    default_interval = REFRESH_DEFAULTS.get(selected_tab, 0)
    refresh_sec = st.slider(
        "Auto-refresh (sec)",
        min_value=0,
        max_value=60,
        value=default_interval,
        step=5,
        help="0 = disabled",
        key="refresh_interval",
    )
    if refresh_sec > 0:
        st_autorefresh(interval=refresh_sec * 1000, key="auto_refresh")

    st.divider()

    # -- Health indicator ------------------------------------------------------
    api = get_api()
    health = api.get("/api/v1/health")
    if health:
        st.markdown("API Online")
    else:
        st.markdown("API Offline")

    # -- Logout ----------------------------------------------------------------
    if st.button("Logout", use_container_width=True):
        st.session_state.clear()
        st.rerun()


# ==============================================================================
#  Tab Router
# ==============================================================================

renderer = TAB_RENDERERS.get(selected_tab)
if renderer:
    renderer()
else:
    st.error(f"Unknown tab: {selected_tab}")
