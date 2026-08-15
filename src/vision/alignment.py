# /opt/smartclass/src/face_align.py
"""
face_align.py — 5-Point Similarity Alignment
SmartClass Attendance v2.0 — Edge Node & Cloud Engine

Ref: Repo keep file — uses SCRFD 5-keypoint output (left_eye, right_eye,
     nose, left_mouth, right_mouth) to warp a 112x112 face crop.
     This is the same normalization used during ArcFace/MobileFaceNet training.
"""

import cv2
import numpy as np

from src.vision.detector import DetectedFace

# ArcFace standard 112x112 reference keypoints
_ARCFACE_SRC = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


def align_face(
    image: np.ndarray, face: DetectedFace, output_size: tuple[int, int] = (112, 112)
) -> np.ndarray:
    """
    Compute an affine warp from the 5 detected keypoints to the ArcFace
    reference positions and return the aligned 112x112 face crop.
    """
    src = face.kps.astype(np.float32)
    dst = _ARCFACE_SRC.copy()

    if output_size != (112, 112):
        scale_x = output_size[0] / 112.0
        scale_y = output_size[1] / 112.0
        dst[:, 0] *= scale_x
        dst[:, 1] *= scale_y

    M = _estimate_norm(src, dst)
    aligned = cv2.warpAffine(
        image, M, output_size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT
    )
    return aligned.astype(np.float32)


def _estimate_norm(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """
    Estimate a similarity transform (rotation + scale + translation) mapping
    src keypoints to dst keypoints using least-squares.
    Returns 2x3 affine matrix.
    """
    assert src.shape == (5, 2) and dst.shape == (5, 2)

    A = np.zeros((10, 4), dtype=np.float64)
    b_vec = np.zeros((10,), dtype=np.float64)

    for i in range(5):
        x, y = src[i, 0], src[i, 1]
        A[2 * i] = [x, -y, 1, 0]
        A[2 * i + 1] = [y, x, 0, 1]
        b_vec[2 * i] = dst[i, 0]
        b_vec[2 * i + 1] = dst[i, 1]

    cond = np.linalg.cond(A)
    if cond > 1e12:
        raise ValueError(f"Keypoints are nearly colinear, unstable affine solve (cond={cond:.2e})")

    result, _, _, _ = np.linalg.lstsq(A, b_vec, rcond=None)
    a, b, c, d = result
    M = np.array([[a, -b, c], [b, a, d]], dtype=np.float32)
    return M


def align_faces_batch(
    images: list[np.ndarray],
    faces_list: list[list[DetectedFace]],
    output_size: tuple[int, int] = (112, 112),
) -> list[list[np.ndarray]]:
    """
    Perform batch 5-point ArcFace alignment across multiple images and face lists.
    """
    batch_aligned: list[list[np.ndarray]] = []
    for img, faces in zip(images, faces_list):
        aligned_list: list[np.ndarray] = []
        for face in faces:
            aligned = align_face(img, face, output_size=output_size)
            aligned_list.append(aligned)
        batch_aligned.append(aligned_list)
    return batch_aligned
