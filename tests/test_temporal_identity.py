"""Unit tests for temporal identity aggregation in Track."""

import os
import sys

import numpy as np

PROJECT_ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC_ROOT = os.path.join(PROJECT_ROOT, "src")
if SRC_ROOT not in sys.path:
    sys.path.insert(0, SRC_ROOT)

from src.tracking.tracker import Track


def _make_track(track_id: int = 1) -> Track:
    """Create a minimal Track for testing temporal aggregation."""
    return Track(
        track_id=track_id,
        bbox=np.array([100, 100, 200, 240], dtype=np.float32),
        kps=np.zeros((5, 2), dtype=np.float32),
        score=0.9,
    )


# ── Basic Vote Accumulation ──────────────────────────────────────────────────


def test_single_vote_does_not_confirm() -> None:
    track = _make_track()
    track.add_candidate_vote("STU001", "Alice", 0.65, 0.15, 0.80)
    confirmed, sid, _sname, _avg_sim, _avg_margin = track.evaluate_identity(
        min_confirm_frames=3
    )
    assert not confirmed
    assert sid == ""


def test_three_consistent_votes_confirm() -> None:
    track = _make_track()
    for _ in range(3):
        track.add_candidate_vote("STU001", "Alice", 0.65, 0.15, 0.80)

    confirmed, sid, sname, avg_sim, avg_margin = track.evaluate_identity(
        min_confirm_frames=3,
        final_similarity_threshold=0.55,
        final_margin_threshold=0.05,
        id_stability_ratio=0.70,
    )
    assert confirmed
    assert sid == "STU001"
    assert sname == "Alice"
    assert abs(avg_sim - 0.65) < 0.01
    assert abs(avg_margin - 0.15) < 0.01


def test_five_votes_confirm_with_higher_confidence() -> None:
    track = _make_track()
    sims = [0.55, 0.60, 0.65, 0.70, 0.75]
    for s in sims:
        track.add_candidate_vote("STU002", "Bob", s, 0.12, 0.90)

    confirmed, sid, _sname, avg_sim, _ = track.evaluate_identity(
        min_confirm_frames=3,
        final_similarity_threshold=0.55,
    )
    assert confirmed
    assert sid == "STU002"
    assert abs(avg_sim - np.mean(sims)) < 0.01


# ── Unstable Votes (Different IDs) ──────────────────────────────────────────


def test_unstable_votes_do_not_confirm() -> None:
    track = _make_track()
    # Alternating IDs — no clear majority
    track.add_candidate_vote("STU001", "Alice", 0.60, 0.10, 0.80)
    track.add_candidate_vote("STU002", "Bob", 0.62, 0.12, 0.80)
    track.add_candidate_vote("STU001", "Alice", 0.61, 0.11, 0.80)
    track.add_candidate_vote("STU003", "Carol", 0.59, 0.09, 0.80)

    confirmed, _sid, _sname, _avg_sim, _avg_margin = track.evaluate_identity(
        min_confirm_frames=3,
        id_stability_ratio=0.70,
    )
    assert not confirmed, "Unstable votes should not confirm (no ID has 70% majority)"


def test_dominant_id_with_minority_noise_confirms() -> None:
    track = _make_track()
    # 4 votes for STU001, 1 for STU002 → 80% stability
    for _ in range(4):
        track.add_candidate_vote("STU001", "Alice", 0.65, 0.15, 0.85)
    track.add_candidate_vote("STU002", "Bob", 0.55, 0.08, 0.70)

    confirmed, sid, _sname, _avg_sim, _avg_margin = track.evaluate_identity(
        min_confirm_frames=3,
        final_similarity_threshold=0.55,
        final_margin_threshold=0.05,
        id_stability_ratio=0.70,
    )
    assert confirmed
    assert sid == "STU001"


# ── Threshold Failures ───────────────────────────────────────────────────────


def test_low_similarity_does_not_confirm() -> None:
    track = _make_track()
    for _ in range(5):
        track.add_candidate_vote("STU001", "Alice", 0.40, 0.10, 0.80)

    confirmed, _, _, avg_sim, _ = track.evaluate_identity(
        min_confirm_frames=3,
        final_similarity_threshold=0.55,
    )
    assert not confirmed
    assert abs(avg_sim - 0.40) < 0.01


def test_low_margin_does_not_confirm() -> None:
    track = _make_track()
    for _ in range(5):
        track.add_candidate_vote("STU001", "Alice", 0.60, 0.02, 0.80)

    confirmed, _, _, _, avg_margin = track.evaluate_identity(
        min_confirm_frames=3,
        final_similarity_threshold=0.55,
        final_margin_threshold=0.05,
    )
    assert not confirmed
    assert abs(avg_margin - 0.02) < 0.01


# ── Rolling Window Cap ───────────────────────────────────────────────────────


def test_rolling_window_capped_at_max() -> None:
    track = _make_track()
    for i in range(20):
        track.add_candidate_vote("STU001", "Alice", 0.60 + i * 0.01, 0.10, 0.80)

    assert len(track.candidate_votes["STU001"]) <= track._MAX_EVIDENCE_WINDOW
    assert len(track.quality_samples) <= track._MAX_EVIDENCE_WINDOW


# ── Total Votes Property ─────────────────────────────────────────────────────


def test_total_candidate_votes_counts_all() -> None:
    track = _make_track()
    track.add_candidate_vote("STU001", "Alice", 0.60, 0.10, 0.80)
    track.add_candidate_vote("STU002", "Bob", 0.55, 0.08, 0.75)
    track.add_candidate_vote("STU001", "Alice", 0.62, 0.12, 0.82)

    assert track.total_candidate_votes == 3


# ── Borderline (below threshold but has votes) ──────────────────────────────


def test_borderline_returns_partial_stats() -> None:
    track = _make_track()
    for _ in range(3):
        track.add_candidate_vote("STU001", "Alice", 0.50, 0.08, 0.70)

    confirmed, _sid, _sname, avg_sim, _avg_margin = track.evaluate_identity(
        min_confirm_frames=3,
        final_similarity_threshold=0.55,
        final_margin_threshold=0.05,
    )
    assert not confirmed
    assert abs(avg_sim - 0.50) < 0.01  # Returns stats even when not confirmed
