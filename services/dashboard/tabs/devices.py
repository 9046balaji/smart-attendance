"""
SmartClass v2.1 — Devices health dashboard tab (enhanced).

Card-based device grid with health indicators (🟢/🟡/🔴),
relative last-seen time, FPS/CPU/MEM metrics, and optional timeline chart.
"""

from __future__ import annotations

from datetime import datetime

import pytz
import streamlit as st

from api_client import get_api
from utils import relative_time

UTC = pytz.UTC


def _device_health(device: dict) -> tuple[str, str, str]:
    """Return (emoji, status_text, card_bg_color) based on device health."""
    last_seen = device.get("last_seen") or device.get("last_heartbeat")
    if not last_seen:
        return "⚪", "UNKNOWN", "#f0f0f0"

    try:
        dt = datetime.fromisoformat(str(last_seen).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        age = (datetime.now(tz=UTC) - dt).total_seconds()
    except (ValueError, TypeError):
        return "⚪", "UNKNOWN", "#f0f0f0"

    if age > 300:
        return "🔴", "OFFLINE", "#FFC7CE"

    fps = device.get("fps", 0)
    cpu = device.get("cpu_percent", 0)
    mem = device.get("memory_percent", 0)

    if (fps and fps < 10) or cpu > 90 or mem > 90:
        return "🟡", "DEGRADED", "#FFEB9C"

    return "🟢", "ONLINE", "#C6EFCE"


def render():
    """Render the Devices tab."""
    st.header("📡 Edge Devices")

    api = get_api()
    devices = api.get("/api/v1/devices")

    if devices is None:
        return

    if not devices:
        st.info("No edge devices registered yet. Devices register automatically on first event.")
        return

    # ── Summary metrics ──────────────────────────────────────────────────
    online = sum(1 for d in devices if _device_health(d)[1] == "ONLINE")
    degraded = sum(1 for d in devices if _device_health(d)[1] == "DEGRADED")
    offline = sum(1 for d in devices if _device_health(d)[1] == "OFFLINE")

    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("Total Devices", len(devices))
    mc2.metric("🟢 Online", online)
    mc3.metric("🟡 Degraded", degraded)
    mc4.metric("🔴 Offline", offline)

    st.markdown("---")

    # ── Card grid ────────────────────────────────────────────────────────
    st.subheader("Device Grid")
    cols_per_row = 3
    for row_start in range(0, len(devices), cols_per_row):
        row_devices = devices[row_start: row_start + cols_per_row]
        cols = st.columns(cols_per_row)
        for col, device in zip(cols, row_devices):
            emoji, status, bg = _device_health(device)
            did = device.get("device_id", "?")
            room = device.get("room_id", "—")
            last = relative_time(device.get("last_seen") or device.get("last_heartbeat"))
            fps = device.get("fps")
            cpu = device.get("cpu_percent")
            mem = device.get("memory_percent")
            events_today = device.get("events_today", "—")

            metrics_lines = ""
            if fps is not None:
                warn = " ⚠️" if fps and fps < 10 else ""
                metrics_lines += f"FPS: {fps:.1f}{warn}<br>"
            if cpu is not None:
                metrics_lines += f"CPU: {cpu:.0f}% | "
            if mem is not None:
                metrics_lines += f"Mem: {mem:.0f}%<br>"
            metrics_lines += f"Events today: {events_today}"

            with col:
                st.markdown(
                    f'<div style="background:{bg};padding:14px;border-radius:8px;'
                    f'border:1px solid #ccc;margin-bottom:8px">'
                    f"<b>{did}</b><br>"
                    f"{emoji} <b>{status}</b><br>"
                    f"Room: {room}<br>"
                    f"Last seen: {last}<br>"
                    f"<small>{metrics_lines}</small>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

    # ── Metrics timeline (optional) ──────────────────────────────────────
    st.markdown("---")
    st.subheader("Device Metrics Timeline")

    device_ids = [d.get("device_id", "?") for d in devices]
    selected_device = st.selectbox("Device", device_ids, key="dev_timeline_sel")

    metrics_data = api.get(f"/api/v1/devices/{selected_device}/metrics", {"hours": 1})
    if metrics_data and isinstance(metrics_data, list) and len(metrics_data) > 1:
        try:
            import plotly.graph_objects as go

            timestamps = [m.get("timestamp", "") for m in metrics_data]
            fps_vals = [m.get("fps", 0) for m in metrics_data]
            cpu_vals = [m.get("cpu_percent", 0) for m in metrics_data]

            fig = go.Figure()
            fig.add_trace(go.Scatter(x=timestamps, y=fps_vals, name="FPS", mode="lines"))
            fig.add_trace(go.Scatter(x=timestamps, y=cpu_vals, name="CPU %", mode="lines"))
            fig.update_layout(height=250, margin=dict(l=0, r=0, t=30, b=0))
            st.plotly_chart(fig, use_container_width=True)
        except ImportError:
            st.info("Install plotly for metrics charts: `pip install plotly`")
    else:
        st.info("No metrics history available for this device.")
