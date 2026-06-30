"""Unit tests for enrollment face augmentation helpers."""

from __future__ import annotations

import numpy as np

from services.api.app.services.enrollment.face_augmentation import (
    compute_quality_weighted_embedding,
    generate_enrollment_fallback_variants,
)


def _make_face(seed: int = 0) -> np.ndarray:
    rng = np.random.RandomState(seed)
    base = rng.randint(0, 255, (112, 112, 3), dtype=np.uint8)
    return base


def test_generate_enrollment_fallback_variants_respects_needed_count() -> None:
    face = _make_face()
    variants = generate_enrollment_fallback_variants(face, needed=3, random_seed=1)
    assert len(variants) == 3
    for img in variants:
        assert img.shape == face.shape
        assert img.dtype == np.uint8


def test_generate_enrollment_fallback_variants_is_deterministic_for_noise_slot() -> (
    None
):
    face = _make_face(2)
    a = generate_enrollment_fallback_variants(face, needed=7, random_seed=99)
    b = generate_enrollment_fallback_variants(face, needed=7, random_seed=99)
    assert len(a) == len(b) == 7
    for ia, ib in zip(a, b, strict=False):
        assert np.array_equal(ia, ib)


def test_compute_quality_weighted_embedding_normalizes_output() -> None:
    e1 = np.ones(512, dtype=np.float32)
    e1 /= np.linalg.norm(e1)
    e2 = np.ones(512, dtype=np.float32)
    e2[:10] *= 0.9
    e2 /= np.linalg.norm(e2)

    out = compute_quality_weighted_embedding([e1, e2])
    assert out.shape == (512,)
    assert out.dtype == np.float32
    norm = float(np.linalg.norm(out))
    assert abs(norm - 1.0) < 1e-4


def test_compute_quality_weighted_embedding_rejects_empty() -> None:
    try:
        compute_quality_weighted_embedding([])
    except ValueError as exc:
        assert "No embeddings" in str(exc)
    else:
        raise AssertionError("Expected ValueError for empty embeddings")
