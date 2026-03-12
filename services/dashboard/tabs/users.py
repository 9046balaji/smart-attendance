"""
SmartClass v2.1 — User management dashboard tab (Doc 10).

CRUD interface for system users: list, create, edit roles, reset passwords.
Visible to superadmin only.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from api_client import get_api
from utils import format_datetime


def render():
    """Render the Users tab."""
    st.header("🔐 User Management")

    api = get_api()

    # ── User list ────────────────────────────────────────────────────────
    users = api.get("/api/v1/users")

    if users is not None and users:
        rows = []
        for u in users:
            rows.append({
                "Username": u.get("username", ""),
                "Display Name": u.get("display_name", ""),
                "Role": u.get("role", ""),
                "Active": "✅" if u.get("is_active", True) else "❌",
                "Created": format_datetime(u.get("created_at")),
                "Last Login": format_datetime(u.get("last_login_at")) or "Never",
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("No users found or user API not available yet.")

    st.markdown("---")

    # ── Create user ──────────────────────────────────────────────────────
    st.subheader("➕ Create User")
    with st.form("create_user_form"):
        c1, c2 = st.columns(2)
        new_username = c1.text_input("Username", key="cu_user")
        new_display = c2.text_input("Display Name", key="cu_display")
        c3, c4 = st.columns(2)
        new_password = c3.text_input("Password", type="password", key="cu_pass")
        new_role = c4.selectbox("Role", ["viewer", "faculty", "admin", "superadmin"], index=1, key="cu_role")

        submitted = st.form_submit_button("Create User", use_container_width=True)
        if submitted:
            if not new_username or not new_password:
                st.warning("Username and password are required.")
            elif len(new_password) < 8:
                st.warning("Password must be at least 8 characters.")
            else:
                result = api.post("/api/v1/users", json={
                    "username": new_username,
                    "display_name": new_display or new_username,
                    "password": new_password,
                    "role": new_role,
                })
                if result:
                    st.success(f"✅ User **{new_username}** created with role **{new_role}**.")
                    st.rerun()

    st.markdown("---")

    # ── Change role ──────────────────────────────────────────────────────
    st.subheader("🔄 Change User Role")
    with st.form("change_role_form"):
        target_user = st.text_input("Username", key="cr_user")
        target_role = st.selectbox("New Role", ["viewer", "faculty", "admin", "superadmin"], key="cr_role")
        role_submit = st.form_submit_button("Update Role", use_container_width=True)
        if role_submit and target_user:
            result = api.put(f"/api/v1/users/{target_user}/role", json={"role": target_role})
            if result:
                st.success(f"✅ Role updated for **{target_user}** → **{target_role}**.")
                st.rerun()

    # ── Reset password ───────────────────────────────────────────────────
    st.subheader("🔑 Reset Password")
    with st.form("reset_pw_form"):
        rp_user = st.text_input("Username", key="rp_user")
        rp_pass = st.text_input("New Password", type="password", key="rp_pass")
        rp_submit = st.form_submit_button("Reset Password", use_container_width=True)
        if rp_submit and rp_user and rp_pass:
            if len(rp_pass) < 8:
                st.warning("Password must be at least 8 characters.")
            else:
                result = api.put(f"/api/v1/users/{rp_user}/password", json={"password": rp_pass})
                if result:
                    st.success(f"✅ Password reset for **{rp_user}**.")
