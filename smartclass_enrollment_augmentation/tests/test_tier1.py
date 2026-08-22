"""
Tests for Tier-1 Classical Augmentor.

Tests all 11 augmentation transforms for correct output shape,
dtype, value range, and specific transform properties.
"""

import numpy as np
import pytest
from pipeline.tier1_classical import Tier1Augmentor


@pytest.fixture
def augmentor() -> Tier1Augmentor:
    """Create a Tier-1 augmentor with default config."""
    return Tier1Augmentor(random_seed=42)


@pytest.fixture
def sample_face() -> np.ndarray:
    """Create a synthetic 112x112 BGR face image for testing."""
    # Create a deterministic test image with varied pixel values
    rng = np.random.RandomState(123)
    face = rng.randint(30, 220, size=(112, 112, 3), dtype=np.uint8)
    return face


class TestTier1AugmentorBasics:
    """Test basic augmentor behavior."""

    def test_augment_returns_10_variants(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """Augment should return exactly 21 named variants.

        Originally 11 variants (audit found 3 bugs in original 10 + motion_blur fix).
        Added 6 more in Phase 1 of audit fixes:
          random_erasing, color_jitter, cutout, downscale_upscale,
          codec_cascade, histogram_stretch.
        Added 4 physics-based variants:
          distance_subpixel, side_window_left, side_window_right, fluorescent_tint.
        Total: 11 + 6 + 4 = 21.
        """
        variants = augmentor.augment(sample_face)
        assert len(variants) == 21


    def test_all_variants_named(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """Each variant should have a non-empty string name."""
        variants = augmentor.augment(sample_face)
        names = [name for name, _ in variants]
        assert all(isinstance(n, str) and len(n) > 0 for n in names)

    def test_all_unique_names(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """All variant names should be unique."""
        variants = augmentor.augment(sample_face)
        names = [name for name, _ in variants]
        assert len(names) == len(set(names))

    def test_all_correct_shape(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """All variants should maintain 112x112x3 shape."""
        variants = augmentor.augment(sample_face)
        for name, img in variants:
            assert img.shape == (112, 112, 3), f"{name} has wrong shape: {img.shape}"

    def test_all_correct_dtype(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """All variants should be uint8."""
        variants = augmentor.augment(sample_face)
        for name, img in variants:
            assert img.dtype == np.uint8, f"{name} has wrong dtype: {img.dtype}"

    def test_all_valid_pixel_range(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """All pixel values should be in [0, 255]."""
        variants = augmentor.augment(sample_face)
        for name, img in variants:
            assert img.min() >= 0, f"{name} has negative pixels"
            assert img.max() <= 255, f"{name} has pixels > 255"


class TestTier1SpecificTransforms:
    """Test individual transform correctness."""

    def test_flip_horizontal_is_mirror(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """Horizontal flip should mirror the image along vertical axis."""
        variants = dict(augmentor.augment(sample_face))
        flipped = variants["flip_horizontal"]
        # Flipping twice should give back the original
        double_flipped = np.flip(flipped, axis=1)
        np.testing.assert_array_equal(sample_face, double_flipped)

    def test_grayscale_has_equal_channels(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """Grayscale variant should have identical B, G, R channels."""
        variants = dict(augmentor.augment(sample_face))
        gray = variants["grayscale"]
        np.testing.assert_array_equal(gray[:, :, 0], gray[:, :, 1])
        np.testing.assert_array_equal(gray[:, :, 1], gray[:, :, 2])

    def test_brightness_up_is_brighter(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """Brightness-up variant should have higher mean intensity."""
        variants = dict(augmentor.augment(sample_face))
        bright = variants["brightness_up"]
        assert bright.mean() > sample_face.mean()

    def test_brightness_down_is_darker(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """Brightness-down variant should have lower mean intensity."""
        variants = dict(augmentor.augment(sample_face))
        dark = variants["brightness_down"]
        assert dark.mean() < sample_face.mean()

    def test_gaussian_blur_reduces_variance(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """Blurred image should have lower pixel variance than original."""
        variants = dict(augmentor.augment(sample_face))
        blurred = variants["gaussian_blur"]
        assert blurred.astype(float).var() < sample_face.astype(float).var()

    def test_noise_changes_pixels(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """Noise variant should differ from original."""
        variants = dict(augmentor.augment(sample_face))
        noisy = variants["iso_noise"]
        assert not np.array_equal(noisy, sample_face)

    def test_jpeg_compress_changes_pixels(
        self, augmentor: Tier1Augmentor, sample_face: np.ndarray
    ) -> None:
        """JPEG compression should introduce lossy changes."""
        variants = dict(augmentor.augment(sample_face))
        compressed = variants["jpeg_compress"]
        # JPEG is lossy, so output should differ from input
        assert not np.array_equal(compressed, sample_face)


class TestTier1Reproducibility:
    """Test that augmentation is reproducible with same seed."""

    def test_same_seed_same_output(self, sample_face: np.ndarray) -> None:
        """Two augmentors with same seed should produce identical noise."""
        aug1 = Tier1Augmentor(random_seed=42)
        aug2 = Tier1Augmentor(random_seed=42)
        v1 = dict(aug1.augment(sample_face))
        v2 = dict(aug2.augment(sample_face))
        np.testing.assert_array_equal(v1["iso_noise"], v2["iso_noise"])

    def test_different_seed_different_output(self, sample_face: np.ndarray) -> None:
        """Two augmentors with different seeds should produce different noise."""
        aug1 = Tier1Augmentor(random_seed=42)
        aug2 = Tier1Augmentor(random_seed=99)
        v1 = dict(aug1.augment(sample_face))
        v2 = dict(aug2.augment(sample_face))
        assert not np.array_equal(v1["iso_noise"], v2["iso_noise"])


class TestTier1InputValidation:
    """Test input validation."""

    def test_rejects_none_input(self, augmentor: Tier1Augmentor) -> None:
        with pytest.raises(ValueError, match=r"None"):
            augmentor.augment(None)

    def test_rejects_wrong_shape(self, augmentor: Tier1Augmentor) -> None:
        wrong = np.zeros((64, 64, 3), dtype=np.uint8)
        with pytest.raises(ValueError, match=r"shape"):
            augmentor.augment(wrong)

    def test_rejects_wrong_dtype(self, augmentor: Tier1Augmentor) -> None:
        wrong = np.zeros((112, 112, 3), dtype=np.float32)
        with pytest.raises(ValueError, match=r"dtype"):
            augmentor.augment(wrong)


class TestAdvertisedVariantCount:
    """The startup log previously hardcoded '17 variants' while augment()
    built 21, so the pipeline misreported its own capacity."""

    def test_declared_count_matches_op_table(self) -> None:
        from pipeline.tier1_classical import Tier1Augmentor

        assert Tier1Augmentor(random_seed=42).variant_count == len(Tier1Augmentor._OP_NAMES)

    def test_augment_emits_every_declared_variant(self, synthetic_face_112) -> None:
        from pipeline.tier1_classical import Tier1Augmentor

        aug = Tier1Augmentor(random_seed=42)
        produced = {name for name, _ in aug.augment(synthetic_face_112)}
        assert produced == set(Tier1Augmentor._OP_NAMES)
        assert len(produced) == aug.variant_count
