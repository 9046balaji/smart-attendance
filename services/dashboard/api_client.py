"""
SmartClass v2.1 — Dashboard API client module.

Provides:
    - Authenticated HTTP client for the FastAPI backend
    - JWT token management (login, refresh, session storage)
    - Typed helper methods: get / post / put / download
    - Error handling: 401 → logout, 403 → permission message
"""

from __future__ import annotations

import requests
import streamlit as st
from config import API_BASE_URL


class APIClient:
    """Authenticated HTTP client for the SmartClass API."""

    def __init__(self) -> None:
        self.base_url = API_BASE_URL

    # ── Auth helpers ─────────────────────────────────────────────────────

    @property
    def _headers(self) -> dict[str, str]:
        token = st.session_state.get("access_token", "")
        return {"Authorization": f"Bearer {token}"}

    # ── Core HTTP verbs ──────────────────────────────────────────────────

    def get(self, endpoint: str, params: dict | None = None, timeout: int = 10):
        """GET request with auth. Returns parsed JSON or *None* on error."""
        try:
            resp = requests.get(
                f"{self.base_url}{endpoint}",
                headers=self._headers,
                params=params,
                timeout=timeout,
            )
            return self._handle(resp)
        except requests.ConnectionError:
            st.error(f"🔴 Cannot connect to API at {self.base_url}. Is the server running?")
            return None
        except requests.Timeout:
            st.error("⏱️ Server took too long to respond. Try again.")
            return None

    def post(
        self,
        endpoint: str,
        json: dict | None = None,
        files: dict | None = None,
        data: dict | None = None,
        timeout: int = 30,
    ):
        """POST request. Pass *files* for multipart uploads."""
        try:
            headers = self._headers
            if files:
                headers = {"Authorization": headers["Authorization"]}
            resp = requests.post(
                f"{self.base_url}{endpoint}",
                headers=headers,
                json=json if not files else None,
                files=files,
                data=data,
                timeout=timeout,
            )
            return self._handle(resp)
        except requests.ConnectionError:
            st.error(f"🔴 Cannot connect to API at {self.base_url}.")
            return None
        except requests.Timeout:
            st.error("⏱️ Server took too long to respond.")
            return None

    def put(self, endpoint: str, json: dict | None = None, timeout: int = 10):
        """PUT request with auth."""
        try:
            resp = requests.put(
                f"{self.base_url}{endpoint}",
                headers=self._headers,
                json=json,
                timeout=timeout,
            )
            return self._handle(resp)
        except requests.ConnectionError:
            st.error(f"🔴 Cannot connect to API at {self.base_url}.")
            return None
        except requests.Timeout:
            st.error("⏱️ Server took too long to respond.")
            return None

    def download(self, endpoint: str, params: dict | None = None, timeout: int = 60) -> bytes | None:
        """GET request returning raw bytes (for XLSX downloads)."""
        try:
            resp = requests.get(
                f"{self.base_url}{endpoint}",
                headers=self._headers,
                params=params,
                timeout=timeout,
            )
            if resp.status_code == 401:
                self._handle_unauthorized()
                return None
            if resp.status_code == 403:
                st.error("🚫 You don't have permission for this action.")
                return None
            if resp.status_code >= 400:
                st.error(f"❌ Server error: {resp.status_code}")
                return None
            return resp.content
        except requests.ConnectionError:
            st.error(f"🔴 Cannot connect to API at {self.base_url}.")
            return None
        except requests.Timeout:
            st.error("⏱️ Download timed out.")
            return None

    # ── Response handling ────────────────────────────────────────────────

    def _handle(self, resp: requests.Response):
        """Common response handler: 401 → logout, 403 → permission msg."""
        if resp.status_code == 401:
            self._handle_unauthorized()
            return None
        if resp.status_code == 403:
            st.error("🚫 You don't have permission for this action.")
            return None
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            st.error(f"❌ API error {resp.status_code}: {detail}")
            return None
        return resp.json()

    def _handle_unauthorized(self):
        """Clear session and force re-login."""
        st.session_state.clear()
        st.warning("🔒 Session expired. Please log in again.")
        st.rerun()

    # ── Login ────────────────────────────────────────────────────────────

    def login(self, username: str, password: str) -> dict | None:
        """Authenticate and store token+role in session state. Returns user dict or None."""
        try:
            resp = requests.post(
                f"{self.base_url}/api/v1/auth/login",
                json={"username": username, "password": password},
                timeout=10,
            )
            if resp.status_code == 200:
                body = resp.json()
                st.session_state["access_token"] = body["access_token"]
                st.session_state["username"] = body["username"]
                st.session_state["role"] = body["role"]
                st.session_state["display_name"] = body.get("display_name", username)
                st.session_state["authenticated"] = True
                return body
            if resp.status_code == 401:
                st.error("Invalid username or password.")
                return None
            st.error(f"Login failed ({resp.status_code})")
            return None
        except requests.ConnectionError:
            st.error(f"🔴 Cannot connect to API at {self.base_url}.")
            return None


def get_api() -> APIClient:
    """Return the shared APIClient singleton (per Streamlit session)."""
    if "api_client" not in st.session_state:
        st.session_state["api_client"] = APIClient()
    return st.session_state["api_client"]
