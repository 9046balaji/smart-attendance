"""
Unit tests for face enhancement pipeline and Retinex algorithms.
"""

import cv2
import numpy as np
import pytest

from src.vision.enhancement import (
    apply_retinex_to_face,
    enhance_face,
    gray_world_white_balance,
    msrcr,
    multi_scale_retinex,
    simplest_color_balance,
    single_scale_retinex,
    unsharp_mask,
)


@pytest.fixture
def sample_image():
    """Create a synthetic 3-channel BGR image with various colors and lighting gradients."""
    h, w = 112, 112
    # Gradient background
    img = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            img[y, x, 0] = int((x / w) * 128)  # Blue gradient
            img[y, x, 1] = int((y / h) * 128)  # Green gradient
            img[y, x, 2] = int(((x + y) / (w + h)) * 128)  # Red gradient
    # Add a bright simulated face center area
    cv2.circle(img, (56, 56), 30, (200, 200, 200), -1)
    return img


def test_gray_world_white_balance(sample_image):
    """Test gray world color temperature normalization."""
    # Apply a strong blue color cast
    blue_cast = sample_image.copy()
    blue_cast[:, :, 0] = np.clip(blue_cast[:, :, 0] * 1.8, 0, 255).astype(np.uint8)
    
    balanced = gray_world_white_balance(blue_cast)
    assert balanced.shape == sample_image.shape
    assert balanced.dtype == np.uint8
    # Assert that the blue channel is pulled closer to the green/red channels
    orig_b_mean = np.mean(blue_cast[:, :, 0])
    balanced_b_mean = np.mean(balanced[:, :, 0])
    assert balanced_b_mean <= orig_b_mean


def test_unsharp_mask(sample_image):
    """Test identity-preserving unsharp mask sharpening."""
    sharpened = unsharp_mask(sample_image, sigma=1.0, strength=0.8)
    assert sharpened.shape == sample_image.shape
    assert sharpened.dtype == np.uint8


def test_retinex_math_ssr_msr_msrcr(sample_image):
    """Test core Retinex logarithmic computations produce valid shapes and non-NaN values."""
    img_float = sample_image.astype(np.float64) + 1.0
    
    ssr = single_scale_retinex(img_float, sigma=15.0)
    assert ssr.shape == sample_image.shape
    assert not np.isnan(ssr).any()
    
    msr = multi_scale_retinex(img_float, sigma_list=[15.0, 80.0])
    assert msr.shape == sample_image.shape
    assert not np.isnan(msr).any()

    msrcr_res = msrcr(sample_image, sigma_list=[15.0, 80.0])
    assert msrcr_res.shape == sample_image.shape
    assert not np.isnan(msrcr_res).any()


def test_simplest_color_balance(sample_image):
    """Test color balance clips range boundaries and rescales values."""
    balanced = simplest_color_balance(sample_image.astype(np.float64), 0.01, 0.01)
    assert balanced.shape == sample_image.shape
    assert balanced.max() <= 255.0
    assert balanced.min() >= 0.0


def test_apply_retinex_to_face(sample_image):
    """Test high-level face retinex utility."""
    res = apply_retinex_to_face(sample_image)
    assert res.shape == sample_image.shape
    assert res.dtype == np.uint8


def test_enhance_face_pipeline_execution(sample_image):
    """Test the complete 4-stage sequential enhancement pipeline on various inputs."""
    # 1. Normal proper uint8 crop
    enhanced = enhance_face(sample_image)
    assert enhanced.shape == sample_image.shape
    assert enhanced.dtype == np.uint8

    # 2. Float32 crops normalized in [0, 1]
    sample_float = sample_image.astype(np.float32) / 255.0
    enhanced_f = enhance_face(sample_float)
    assert enhanced_f.shape == sample_image.shape
    assert enhanced_f.dtype == np.uint8

    # 3. Small crops (triggers smart denoising)
    small_crop = cv2.resize(sample_image, (32, 32))
    enhanced_s = enhance_face(small_crop)
    assert enhanced_s.shape == (32, 32, 3)
    assert enhanced_s.dtype == np.uint8

    # 4. Large crops
    large_crop = cv2.resize(sample_image, (160, 160))
    enhanced_l = enhance_face(large_crop)
    assert enhanced_l.shape == (160, 160, 3)
    assert enhanced_l.dtype == np.uint8
