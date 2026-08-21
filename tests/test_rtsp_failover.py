"""Test suite for Phase 2: Multi-Camera Edge RTSP Failover Manager."""
from src.tracking.capture import RTSPStreamFailoverManager


def test_rtsp_failover_initialization():
    mgr = RTSPStreamFailoverManager(
        primary_url="rtsp://192.168.1.100/stream1",
        backup_url="rtsp://192.168.1.101/stream2",
        max_failures=3,
    )
    assert mgr.current_url == "rtsp://192.168.1.100/stream1"
    assert mgr.active_stream == "primary"
    assert mgr.failure_count == 0


def test_rtsp_failover_switches_on_threshold():
    mgr = RTSPStreamFailoverManager(
        primary_url="rtsp://192.168.1.100/stream1",
        backup_url="rtsp://192.168.1.101/stream2",
        max_failures=3,
    )
    mgr.record_failure()
    assert mgr.active_stream == "primary"
    mgr.record_failure()
    assert mgr.active_stream == "primary"
    # Third failure exceeds threshold -> switch to backup
    new_url = mgr.record_failure()
    assert new_url == "rtsp://192.168.1.101/stream2"
    assert mgr.active_stream == "backup"


def test_rtsp_failover_success_resets_count():
    mgr = RTSPStreamFailoverManager(
        primary_url="rtsp://192.168.1.100/stream1",
        backup_url="rtsp://192.168.1.101/stream2",
        max_failures=3,
    )
    mgr.record_failure()
    mgr.record_failure()
    assert mgr.failure_count == 2
    mgr.record_success()
    assert mgr.failure_count == 0


def test_rtsp_reset_to_primary():
    mgr = RTSPStreamFailoverManager(
        primary_url="rtsp://192.168.1.100/stream1",
        backup_url="rtsp://192.168.1.101/stream2",
        max_failures=1,
    )
    mgr.record_failure()
    assert mgr.active_stream == "backup"
    mgr.reset_to_primary()
    assert mgr.active_stream == "primary"
    assert mgr.current_url == "rtsp://192.168.1.100/stream1"
