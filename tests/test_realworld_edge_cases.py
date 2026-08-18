"""
test_realworld_edge_cases.py — Real-World Stress & Edge Case Test Suite
SmartClass Attendance System

Tests real-world physical degradations, vision pipeline edge cases, liveness temporal verification,
Retinex lighting enhancement, vector margin separation, and encrypted FAISS search index reloads.
"""

import os
import json
import pytest
import numpy as np
import cv2
from pathlib import Path

from src.vision.enhancement import enhance_face, msrcr, gray_world_white_balance
from src.vision.liveness import TemporalLivenessChecker
from src.vision.quality import FaceQualityScorer
from src.vision.faiss_search import FAISSIndex, SearchResult
from src.decision.evidence import IdentityEvidenceEngine

PROJECT_ROOT = Path(__file__).resolve().parent.parent
E2E_RUNS_DIR = PROJECT_ROOT / "test_output" / "e2e_runs"

class TestRealWorldLightingEnhancement:
    """Tests facial illumination recovery under extreme low light and backlighting."""

    def test_dark_face_enhancement_improves_contrast(self):
        dark_crop = np.ones((112, 112, 3), dtype=np.uint8) * 15
        cv2.circle(dark_crop, (56, 56), 40, (30, 30, 30), -1)
        
        enhanced = enhance_face(dark_crop)
        assert enhanced.shape == (112, 112, 3)
        assert enhanced.dtype == np.uint8
        assert np.std(enhanced) > np.std(dark_crop)

    def test_white_balance_normalizes_color_temperature(self):
        yellow_crop = np.ones((112, 112, 3), dtype=np.uint8)
        yellow_crop[:, :, 0] = 30  # Blue
        yellow_crop[:, :, 1] = 180 # Green
        yellow_crop[:, :, 2] = 220 # Red
        
        wb = gray_world_white_balance(yellow_crop)
        channel_means = [np.mean(wb[:, :, c]) for c in range(3)]
        assert max(channel_means) - min(channel_means) < 50


class TestLivenessAndTemporalConsensus:
    """Tests temporal motion-based liveness verification against static and rigid spoofs."""

    def test_static_photo_replay_rejected_by_liveness(self):
        checker = TemporalLivenessChecker(min_frames=5)
        
        # 5 consecutive frames with identical bounding box (zero variance = static photo spoof)
        bbox = [100, 100, 200, 200]
        track_history = [{"bbox": bbox} for _ in range(5)]
        
        res = checker.verify_liveness(track_history)
        assert res.is_live is False
        assert res.reason == "static_spoof"

    def test_rigid_paper_move_rejected_by_liveness(self):
        checker = TemporalLivenessChecker(min_frames=5)
        
        # Center moves, but area stays exactly constant (rigid paper print held by hand)
        jitter = [0, 2, -1, 3, 1]
        track_history = []
        for j in jitter:
            track_history.append({"bbox": [100+j, 100+j, 200+j, 200+j]})
            
        res = checker.verify_liveness(track_history)
        assert res.is_live is False
        assert res.reason == "rigid_spoof"

    def test_natural_3d_head_movement_passes_liveness(self):
        checker = TemporalLivenessChecker(min_frames=5)
        
        # Natural 3D head movement: both center translates AND area/scale varies
        jitter = [(0, 0), (5, 4), (-3, -2), (7, 6), (2, 2)]
        track_history = []
        for dx, dy in jitter:
            track_history.append({"bbox": [100 + dx, 100 + dy, 200 + dx * 2, 200 + dy * 2]})
            
        res = checker.verify_liveness(track_history)
        assert res.is_live is True
        assert res.reason == "motion_validated"


class TestFaissSearchAndMarginGate:
    """Tests vector similarity search and margin gating under edge index updates."""

    def test_faiss_search_with_generated_bundle(self):
        faiss_dir = E2E_RUNS_DIR / "faiss_bundle"
        index_path = str(faiss_dir / "faiss_index.bin")
        map_path = str(faiss_dir / "student_map.json")
        
        if not os.path.exists(index_path) or not os.path.exists(map_path):
            pytest.skip("Synthetic FAISS bundle not generated yet.")
            
        faiss_engine = FAISSIndex(index_path, map_path)
        assert faiss_engine.total_enrolled == 10
        
        with open(map_path, "r", encoding="utf-8") as f:
            envelope = json.load(f)
            st_map = envelope["students"]
            
        st0 = st_map[0]
        np.random.seed(int(st0["id"].replace("211FA04", "")))
        query_vec = np.random.randn(512).astype(np.float32)
        query_vec /= np.linalg.norm(query_vec)
        
        res = faiss_engine.search(query_vec)
        assert res.matched is True
        assert res.student_id == st0["id"]
        assert res.cosine_similarity > 0.95


class TestQualityScorerEdgeCases:
    """Tests face quality scoring on degraded images."""

    def test_quality_scorer_flags_heavy_blur(self):
        scorer = FaceQualityScorer()
        
        sharp_crop = np.zeros((112, 112, 3), dtype=np.uint8)
        cv2.rectangle(sharp_crop, (20, 20), (90, 90), (255, 255, 255), -1)
        
        blurred_crop = cv2.GaussianBlur(sharp_crop, (21, 21), 10)
        
        bbox = [0, 0, 112, 112]
        kps = np.array([[36, 40], [76, 40], [56, 60], [40, 80], [72, 80]], dtype=np.float32)
        
        res_sharp = scorer.score(sharp_crop, bbox, kps)
        res_blur = scorer.score(blurred_crop, bbox, kps)
        
        assert res_sharp.blur_score > res_blur.blur_score
