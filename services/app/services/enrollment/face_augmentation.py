"""Lightweight face augmentation helpers for API enrollment fallback.

These transforms are intentionally conservative and run on already aligned
face crops. They are used only to supplement multi-image enrollment when
valid single-face captures are below the required minimum.
"""

from __future__ import annotations

from collections.abc import Sequence

# Deferred import: this module sits on the `import app.main` path, so the
# cost below was paid by every uvicorn worker at startup regardless of
# whether it ever ran this code. See app/core/lazy.py for the measurements.
# cv2: +39 MB, 0.32s
from app.core.lazy import lazy_import

cv2 = lazy_import("cv2")
import numpy as np


def generate_enrollment_fallback_variants(
    aligned_face: np.ndarray,
    needed: int,
    random_seed: int = 42,
) -> list[np.ndarray]:
    """Generate conservative fallback variants from one aligned face crop.

    Args:
        aligned_face: Face crop in BGR uint8 format (typically 112x112x3).
        needed: Maximum number of variants to return.
        random_seed: Seed for deterministic noise variant.

    Returns:
        List of variant images (possibly empty).
    """
    if needed <= 0:
        return []
    if aligned_face is None or aligned_face.size == 0:
        return []

    face = aligned_face.astype(np.uint8, copy=False)
    h, w = face.shape[:2]
    center = (w / 2.0, h / 2.0)
    rng = np.random.RandomState(random_seed)

    candidates: list[np.ndarray] = []

    # Small tilt variants that preserve identity while introducing pose diversity.
    for angle in (-8.0, 8.0):
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(
            face,
            matrix,
            (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        candidates.append(rotated)

    # Exposure adjustments for minor lighting differences.
    candidates.append(cv2.convertScaleAbs(face, alpha=1.12, beta=0))
    candidates.append(cv2.convertScaleAbs(face, alpha=0.9, beta=0))

    # Mild blur and mirrored face are common camera/viewpoint artifacts.
    candidates.append(cv2.GaussianBlur(face, (3, 3), 0))
    candidates.append(cv2.flip(face, 1))

    # Low-level sensor noise variant (deterministic via seed).
    noise = rng.normal(0, 6, face.shape).astype(np.float32)
    noisy = np.clip(face.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    candidates.append(noisy)

    return candidates[:needed]


def compute_quality_weighted_embedding(embeddings: Sequence[np.ndarray]) -> np.ndarray:
    """Compute a quality-weighted embedding centroid.

    Weighting strategy:
    1) compute simple centroid
    2) score each embedding by cosine similarity to centroid
    3) clip negative weights and normalize
    4) weighted average + L2 normalization
    """
    if not embeddings:
        raise ValueError("No embeddings provided.")

    emb_matrix = np.vstack([np.asarray(e, dtype=np.float32) for e in embeddings])
    centroid = emb_matrix.mean(axis=0)
    centroid_norm = float(np.linalg.norm(centroid))
    if centroid_norm > 1e-10:
        centroid = centroid / centroid_norm
        weights = (emb_matrix @ centroid).clip(min=0)
        total = float(weights.sum())
        if total > 1e-6:
            weights = weights / total
            final_embedding = (weights[:, np.newaxis] * emb_matrix).sum(axis=0)
        else:
            final_embedding = emb_matrix.mean(axis=0)
    else:
        final_embedding = emb_matrix.mean(axis=0)

    final_norm = float(np.linalg.norm(final_embedding))
    if final_norm > 1e-10:
        final_embedding = final_embedding / final_norm
    return final_embedding.astype(np.float32)
