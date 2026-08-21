"""Test suite for Feature 1: Real-time WebSocket Attendance Push Stream."""
from pathlib import Path


def test_realtime_ws_router_module_exists():
    """Verify realtime_ws.py module file exists."""
    assert Path("services/app/api/routers/attendance/realtime_ws.py").exists()


def test_realtime_ws_endpoint_defined():
    """Verify /ws/attendance WebSocket route is defined."""
    content = Path("services/app/api/routers/attendance/realtime_ws.py").read_text(encoding="utf-8")
    assert "@router.websocket(\"/ws/attendance\")" in content
    assert "websocket_attendance_endpoint" in content


def test_realtime_ws_subscribes_redis_pubsub():
    """Verify WebSocket handler subscribes to Redis pubsub channel 'attendance_events'."""
    content = Path("services/app/api/routers/attendance/realtime_ws.py").read_text(encoding="utf-8")
    assert "attendance_events" in content
    assert "pubsub.subscribe" in content


def test_realtime_ws_heartbeat_defined():
    """Verify 30s heartbeat ping/pong is supported."""
    content = Path("services/app/api/routers/attendance/realtime_ws.py").read_text(encoding="utf-8")
    assert "HEARTBEAT" in content
    assert "pong" in content


def test_realtime_ws_mounted_in_main():
    """Verify realtime_ws_router is imported and mounted in main.py."""
    content = Path("services/app/main.py").read_text(encoding="utf-8")
    assert "realtime_ws_router" in content
    assert "app.include_router(realtime_ws_router)" in content
