"""
Unit Tests for Advanced Backend Services Features:
- Section FAISS Bundle SHA-256 Checksum Computation
- Exam Period Holiday Validator
- CSV Defaulter Report Bytes Exporter
"""

import pytest
from datetime import date
from app.services.faiss.section_faiss import compute_bundle_sha256
from app.services.timetable.holidays import is_exam_period
from app.services.reporting.report_phase2 import generate_defaulters_csv_bytes


def test_compute_bundle_sha256():
    sample_bytes = b"FAISS_VECTOR_BUNDLE_PAYLOAD_TEST"
    hash_hex = compute_bundle_sha256(sample_bytes)
    assert len(hash_hex) == 64
    assert compute_bundle_sha256(b"") == ""


def test_is_exam_period():
    ranges = [
        (date(2026, 11, 10), date(2026, 11, 25)),
        (date(2026, 12, 1), date(2026, 12, 15)),
    ]
    assert is_exam_period(date(2026, 11, 15), ranges) is True
    assert is_exam_period(date(2026, 11, 5), ranges) is False
    assert is_exam_period(date(2026, 11, 15), None) is False


def test_generate_defaulters_csv_bytes():
    class DummyStatus:
        value = "barred"

    class DummyDefaulter:
        student_id = "STD_1001"
        name = "John Doe"
        section_id = "SEC_A"
        defaulter_subjects = [1, 2]
        overall_status = DummyStatus()

    defaulter = DummyDefaulter()
    csv_bytes = generate_defaulters_csv_bytes([defaulter])
    assert isinstance(csv_bytes, bytes)
    csv_str = csv_bytes.decode("utf-8")
    assert "STD_1001" in csv_str
    assert "John Doe" in csv_str
    assert "BARRED" in csv_str
