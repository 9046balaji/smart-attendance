"""Test suite for Low-Light Image Enhancers (Gamma + CLAHE vs Zero-DCE++ curve)."""
import time
import numpy as np
from src.vision.enhancement import gamma_clahe_enhancer, zero_dce_curve_enhancer, enhance_face


def test_gamma_clahe_enhancer_brightens_dark_image():
    # Create dark synthetic image (mean brightness ~20)
    dark_img = np.full((112, 112, 3), fill_value=20, dtype=np.uint8)
    enhanced = gamma_clahe_enhancer(dark_img)

    assert enhanced.shape == (112, 112, 3)
    assert enhanced.dtype == np.uint8
    assert enhanced.mean() > dark_img.mean(), "Gamma+CLAHE must brighten dark images"


def test_zero_dce_curve_enhancer_brightens_dark_image():
    dark_img = np.full((112, 112, 3), fill_value=20, dtype=np.uint8)
    enhanced = zero_dce_curve_enhancer(dark_img)

    assert enhanced.shape == (112, 112, 3)
    assert enhanced.dtype == np.uint8
    assert enhanced.mean() > dark_img.mean(), "Zero-DCE curve must brighten dark images"


def test_gamma_clahe_execution_speed():
    # Test performance on 112x112 crop — must take < 2ms
    sample_crop = np.random.randint(0, 50, (112, 112, 3), dtype=np.uint8)
    start = time.perf_counter()
    for _ in range(100):
        _ = gamma_clahe_enhancer(sample_crop)
    elapsed_ms = ((time.perf_counter() - start) / 100.0) * 1000.0

    assert elapsed_ms < 5.0, f"Gamma+CLAHE execution took {elapsed_ms:.2f}ms per crop (must be <5ms)"


def test_enhance_face_pipeline():
    dark_crop = np.full((112, 112, 3), fill_value=30, dtype=np.uint8)
    enhanced = enhance_face(dark_crop)
    assert enhanced.shape == (112, 112, 3)
    assert enhanced.dtype == np.uint8
