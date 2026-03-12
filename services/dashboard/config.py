"""
SmartClass v2.1 — Dashboard configuration module.

Provides:
    - Institution branding (name, logo URL, colors)
    - API base URL and connection settings
    - Auto-refresh interval configuration
    - Timezone and date-format settings
"""

import os

# ── API Connection ───────────────────────────────────────────────────────────
API_BASE_URL: str = os.getenv("API_URL", "http://localhost:8000")

# ── Timezone / Date Formats ──────────────────────────────────────────────────
TIMEZONE = "Asia/Kolkata"
DATETIME_FORMAT = "%d-%b-%Y %I:%M %p"
DATE_FORMAT = "%d-%b-%Y"
TIME_FORMAT = "%I:%M %p"

# ── Branding ─────────────────────────────────────────────────────────────────
BRANDING = {
    "title": "SmartClass Attendance",
    "subtitle": "VFSTR :: Vadlamudi",
    "icon": "🎓",
    "logo_path": os.path.join(os.path.dirname(__file__), "assets", "logo.png"),
    "primary_color": "#1a237e",       # VFSTR blue
    "accent_color": "#ff6f00",        # VFSTR orange
}

# ── Auto-Refresh Defaults (seconds, 0 = disabled) ───────────────────────────
REFRESH_DEFAULTS: dict[str, int] = {
    "Overview": 15,
    "Attendance": 30,
    "Sessions": 30,
    "Override": 0,
    "Students": 0,
    "Timetable": 0,
    "Summary": 0,
    "Devices": 10,
    "Users": 0,
    "Audit Log": 0,
}

# ── Role → visible tabs mapping ─────────────────────────────────────────────
ROLE_TABS: dict[str, list[str]] = {
    "superadmin": [
        "Overview", "Attendance", "Sessions", "Override", "Students",
        "Timetable", "Summary", "Devices", "Users", "Audit Log",
    ],
    "admin": [
        "Overview", "Attendance", "Sessions", "Override", "Students",
        "Timetable", "Summary", "Devices",
    ],
    "faculty": [
        "Overview", "Attendance", "Sessions", "Override", "Summary",
    ],
    "viewer": [
        "Overview", "Attendance", "Summary",
    ],
}

# ── Tab Icons ────────────────────────────────────────────────────────────────
TAB_ICONS: dict[str, str] = {
    "Overview": "📊",
    "Attendance": "📋",
    "Sessions": "📅",
    "Override": "✏️",
    "Students": "👥",
    "Timetable": "🗓️",
    "Summary": "📈",
    "Devices": "📡",
    "Users": "🔐",
    "Audit Log": "📜",
}

# ── Custom CSS ───────────────────────────────────────────────────────────────
CUSTOM_CSS = """
<style>
    [data-testid="stSidebar"] {
        background-color: #f8f9fa;
    }
    [data-testid="stMetric"] {
        background-color: #ffffff;
        border: 1px solid #e0e0e0;
        border-radius: 8px;
        padding: 12px;
    }
    #MainMenu, footer { display: none; }
</style>
"""
