"""
Tests for the source-image quality gates now wired into validate_photos.py.

``utils/quality_checks.py`` was previously orphaned — no module imported it.
Its resolution gate assumed the face occupies 15% of the frame, which rejects
tightly cropped ID photos where the face fills most of it. These tests pin the
face-aware behaviour so the gate discriminates genuinely unusable captures
instead of failing an entire cohort.
"""

import numpy as np
import pytest
from utils.quality_checks import check_lighting, check_resolution
from validate_photos import _worst_status


def _img(w: int, h: int, value: int = 128) -> np.ndarray:
    """Uniform-ish image with mild texture so std-dev checks behave."""
    rng = np.random.RandomState(0)
    base = np.full((h, w, 3), value, dtype=np.uint8)
    noise = rng.randint(-18, 18, (h, w, 3))
    return np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)


class TestResolutionIsFaceAware:
    def test_cropped_portrait_passes(self) -> None:
        """A 476x476 ID photo is the real cohort shape and must not reject."""
        assert check_resolution(_img(476, 476), face_ratio=0.22)["status"] == "PASS"

    def test_rejects_when_face_below_recognizer_input(self) -> None:
        res = check_resolution(_img(200, 200), face_ratio=0.22)
        assert res["status"] == "REJECT"
        assert "112x112" in " ".join(res["issues"])

    def test_flags_thin_margin_above_input(self) -> None:
        assert check_resolution(_img(300, 300), face_ratio=0.22)["status"] == "FLAG"

    def test_rejects_image_smaller_than_recognizer_input(self) -> None:
        assert check_resolution(_img(80, 80), face_ratio=0.5)["status"] == "REJECT"

    def test_measured_ratio_overrides_frame_size(self) -> None:
        """Frame megapixels must not flag once the face is measured and ample."""
        res = check_resolution(_img(476, 476), face_ratio=0.30)
        assert res["status"] == "PASS"
        assert res["issues"] == []

    def test_unmeasured_low_res_still_flags(self) -> None:
        """Without a measured face the gate stays conservative."""
        res = check_resolution(_img(476, 476))
        assert res["status"] in {"FLAG", "REJECT"}

    def test_large_frame_small_face_rejects(self) -> None:
        """The failure the old whole-frame rule missed: big photo, tiny face."""
        res = check_resolution(_img(4000, 3000), face_ratio=0.0008)
        assert res["status"] == "REJECT"


class TestLightingGate:
    def test_rejects_too_dark(self) -> None:
        assert check_lighting(_img(476, 476, value=18))["status"] == "REJECT"

    def test_rejects_overexposed(self) -> None:
        assert check_lighting(_img(476, 476, value=248))["status"] == "REJECT"

    def test_accepts_normal_exposure(self) -> None:
        assert check_lighting(_img(476, 476, value=128))["status"] in {"PASS", "FLAG"}


class TestWorstStatus:
    @pytest.mark.parametrize(
        "given,expected",
        [
            (("PASS", "PASS", "PASS"), "PASS"),
            (("PASS", "FLAG", "PASS"), "FLAG"),
            (("PASS", "FLAG", "REJECT"), "REJECT"),
            (("REVIEW", "FLAG", ""), "REVIEW"),
            (("", "", ""), "PASS"),
        ],
    )
    def test_severity_ordering(self, given: tuple, expected: str) -> None:
        assert _worst_status(*given) == expected

    def test_source_gate_can_escalate_a_passing_face(self) -> None:
        """A confidently detected face in an unusable capture must not PASS."""
        assert _worst_status("PASS", "REJECT", "PASS") == "REJECT"
