"""
Tests for Tier-2 Pose Synthesizer.

Tests illumination gradients, occlusion masks, distance simulation,
roll variants, and input validation. MediaPipe-dependent tests are
skipped if MediaPipe is not available.
"""

import numpy as np
import pytest

from pipeline.tier2_pose import Tier2PoseSynthesizer, Tier2Config


@pytest.fixture
def synthesizer() -> Tier2PoseSynthesizer:
    """Create a Tier-2 synthesizer with default config."""
    return Tier2PoseSynthesizer(random_seed=42)


@pytest.fixture
def sample_face() -> np.ndarray:
    """Create a synthetic 112×112 BGR face image."""
    rng = np.random.RandomState(123)
    return rng.randint(30, 220, size=(112, 112, 3), dtype=np.uint8)


class TestTier2BasicBehavior:
    """Test basic augmentation output."""

    def test_augment_returns_list(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """Augment should return a list of tuples."""
        variants = synthesizer.augment(sample_face)
        assert isinstance(variants, list)
        for item in variants:
            assert isinstance(item, tuple)
            assert len(item) == 2
            assert isinstance(item[0], str)  # name
            assert isinstance(item[1], np.ndarray)  # image

    def test_all_correct_shape(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """All variants should maintain 112×112×3 shape."""
        variants = synthesizer.augment(sample_face)
        for name, img in variants:
            assert img.shape == (112, 112, 3), f"{name}: shape {img.shape}"

    def test_all_correct_dtype(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """All variants should be uint8."""
        variants = synthesizer.augment(sample_face)
        for name, img in variants:
            assert img.dtype == np.uint8, f"{name}: dtype {img.dtype}"

    def test_minimum_variants_without_mediapipe(
        self, sample_face: np.ndarray
    ) -> None:
        """Even without MediaPipe, should produce illumination + occlusion + distance + roll."""
        synth = Tier2PoseSynthesizer(random_seed=42)
        variants = synth.augment(sample_face)
        names = [n for n, _ in variants]
        # At minimum: 3 illumination + 3 occlusion + 2 distance + 2 roll = 10
        # (glasses depends on library being present)
        assert len(variants) >= 10, f"Got only {len(variants)} variants: {names}"


class TestTier2Illumination:
    """Test synthetic illumination variants."""

    def test_left_illumination_gradient(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """Left illumination: left side should be brighter than right."""
        variants = dict(synthesizer.augment(sample_face))
        if "illum_side_left" in variants:
            img = variants["illum_side_left"]
            left_mean = img[:, :20].mean()
            right_mean = img[:, -20:].mean()
            assert left_mean > right_mean, "Left side should be brighter"

    def test_right_illumination_gradient(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """Right illumination: right side should be brighter than left."""
        variants = dict(synthesizer.augment(sample_face))
        if "illum_side_right" in variants:
            img = variants["illum_side_right"]
            left_mean = img[:, :20].mean()
            right_mean = img[:, -20:].mean()
            assert right_mean > left_mean, "Right side should be brighter"


class TestTier2Occlusion:
    """Test occlusion mask variants."""

    def test_top_occlusion_has_black_top(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """Top occlusion should have black pixels in top region."""
        variants = dict(synthesizer.augment(sample_face))
        if "occlude_top" in variants:
            img = variants["occlude_top"]
            top_region = img[:22, :]  # 20% of 112 ≈ 22 pixels
            assert top_region.sum() == 0, "Top region should be black"

    def test_left_occlusion_has_black_left(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """Left occlusion should have black pixels on left side."""
        variants = dict(synthesizer.augment(sample_face))
        if "occlude_left" in variants:
            img = variants["occlude_left"]
            left_region = img[:, :33]  # 30% of 112 ≈ 33 pixels
            assert left_region.sum() == 0, "Left region should be black"

    def test_bottom_occlusion_has_black_bottom(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """Bottom occlusion should have black pixels in bottom region."""
        variants = dict(synthesizer.augment(sample_face))
        if "occlude_bottom" in variants:
            img = variants["occlude_bottom"]
            bottom_region = img[-33:, :]  # 30% of 112 ≈ 33 pixels
            assert bottom_region.sum() == 0, "Bottom region should be black"


class TestTier2Distance:
    """Test distance simulation variants."""

    def test_distance_far_is_blurrier(
        self, synthesizer: Tier2PoseSynthesizer, sample_face: np.ndarray
    ) -> None:
        """Far distance should produce a blurrier image (lower variance)."""
        import cv2

        variants = dict(synthesizer.augment(sample_face))
        if "distance_far" in variants:
            far = variants["distance_far"]
            orig_var = cv2.Laplacian(
                cv2.cvtColor(sample_face, cv2.COLOR_BGR2GRAY), cv2.CV_64F
            ).var()
            far_var = cv2.Laplacian(
                cv2.cvtColor(far, cv2.COLOR_BGR2GRAY), cv2.CV_64F
            ).var()
            assert far_var < orig_var, "Far image should be blurrier"


class TestTier2InputValidation:
    """Test input validation."""

    def test_rejects_wrong_shape(
        self, synthesizer: Tier2PoseSynthesizer
    ) -> None:
        wrong = np.zeros((64, 64, 3), dtype=np.uint8)
        with pytest.raises(ValueError):
            synthesizer.augment(wrong)

    def test_rejects_none_input(
        self, synthesizer: Tier2PoseSynthesizer
    ) -> None:
        with pytest.raises(ValueError):
            synthesizer.augment(None)
