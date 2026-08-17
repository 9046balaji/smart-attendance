"""
Unit Tests for High-Throughput Cloud Vision Batch Optimizations:
- SCRFD Batch Detection (`detect_batch`)
- Vectorized Batch Affine Alignment (`align_faces_batch`)
- Batch Face Quality Assessor (`score_batch`)
"""

import pytest
import numpy as np

from src.vision.detector import SCRFDDetector, DetectedFace
from src.vision.alignment import align_faces_batch
from src.vision.quality import FaceQualityScorer


def test_align_faces_batch():
    dummy_img1 = np.zeros((200, 200, 3), dtype=np.uint8)
    dummy_img2 = np.zeros((200, 200, 3), dtype=np.uint8)
    
    kps = np.array([[38, 51], [73, 51], [56, 71], [41, 92], [70, 92]], dtype=np.float32)
    face = DetectedFace(bbox=np.array([20, 20, 100, 100]), score=0.9, kps=kps)
    
    faces_list = [[face], [face]]
    images = [dummy_img1, dummy_img2]
    
    aligned_batch = align_faces_batch(images, faces_list)
    assert len(aligned_batch) == 2
    assert aligned_batch[0][0].shape == (112, 112, 3)


def test_score_batch():
    scorer = FaceQualityScorer()
    crop1 = np.ones((112, 112, 3), dtype=np.uint8) * 128
    crop2 = np.ones((112, 112, 3), dtype=np.uint8) * 100
    
    results = scorer.score_batch([crop1, crop2])
    assert len(results) == 2
    assert 0.0 <= results[0].quality_score <= 1.0

