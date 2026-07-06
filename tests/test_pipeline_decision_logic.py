"""Unit tests for edge pipeline recognition gates and throttling behavior."""

import os
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("faiss")

PROJECT_ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC_ROOT = os.path.join(PROJECT_ROOT, "src")
if SRC_ROOT not in sys.path:
    sys.path.insert(0, SRC_ROOT)

from main_pipeline import CameraPipeline


def test_top2_margin_gate_accepts_clear_match() -> None:
    assert CameraPipeline._passes_recognition_gate(
        top1_student_id="241FA18001",
        top1_similarity=0.81,
        top2_similarity=0.67,
        accept_threshold=0.60,
        margin_threshold=0.08,
    )


def test_top2_margin_gate_rejects_ambiguous_match() -> None:
    assert not CameraPipeline._passes_recognition_gate(
        top1_student_id="241FA18001",
        top1_similarity=0.81,
        top2_similarity=0.76,
        accept_threshold=0.60,
        margin_threshold=0.08,
    )


def test_top2_margin_gate_rejects_below_threshold() -> None:
    assert not CameraPipeline._passes_recognition_gate(
        top1_student_id="241FA18001",
        top1_similarity=0.58,
        top2_similarity=0.20,
        accept_threshold=0.60,
        margin_threshold=0.08,
    )


def test_geometry_gate_accepts_frontal_face_shape() -> None:
    track = SimpleNamespace(
        bbox=[100.0, 100.0, 220.0, 260.0],
        kps=[
            [130.0, 150.0],
            [190.0, 151.0],
            [160.0, 185.0],
            [138.0, 220.0],
            [182.0, 220.0],
        ],
    )
    assert CameraPipeline._is_track_geometry_valid(track)


def test_geometry_gate_rejects_bad_eye_alignment() -> None:
    track = SimpleNamespace(
        bbox=[100.0, 100.0, 220.0, 260.0],
        kps=[
            [130.0, 145.0],
            [138.0, 170.0],
            [160.0, 185.0],
            [138.0, 220.0],
            [182.0, 220.0],
        ],
    )
    assert not CameraPipeline._is_track_geometry_valid(track)


def test_track_attempt_throttle_blocks_immediate_retry() -> None:
    pipe = CameraPipeline.__new__(CameraPipeline)
    pipe._attempt_min_interval_sec = 0.75

    track = SimpleNamespace(last_attempt_ts=10.0)
    assert not pipe._can_attempt_recognition(track, now_ts=10.2)
    assert pipe._can_attempt_recognition(track, now_ts=10.9)


def test_is_clock_valid() -> None:
    from unittest.mock import patch

    # 1. Test valid year (e.g. 2026)
    with patch("main_pipeline.datetime") as mock_datetime:
        mock_datetime.fromtimestamp.return_value.year = 2026
        mock_datetime.utcnow.return_value.year = 2026
        assert CameraPipeline._is_clock_valid()

    # 2. Test reset year (1970)
    with patch("main_pipeline.datetime") as mock_datetime:
        mock_datetime.fromtimestamp.return_value.year = 2026
        mock_datetime.utcnow.return_value.year = 1970
        assert not CameraPipeline._is_clock_valid()

    # 3. Test future year (2050)
    with patch("main_pipeline.datetime") as mock_datetime:
        mock_datetime.fromtimestamp.return_value.year = 2026
        mock_datetime.utcnow.return_value.year = 2050
        assert not CameraPipeline._is_clock_valid()
