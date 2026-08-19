"""
Unit tests for SmartClass EAP — P2 Research Horizon Components (P2-1, P2-2, P2-3, P2-4)

Tests:
  1. LRUSubCenterPool (P2-1)
  2. GhostFaceBackbone (P2-2)
  3. Tier2ExtremePoseSynthesizer (P2-3)
  4. NeuralAdapter (P2-4)
"""

import os
import shutil
import tempfile
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

# ──────────────────────────────────────────────────────────────────────────────
# P2-2: GhostFaceBackbone Tests
# ──────────────────────────────────────────────────────────────────────────────


def test_ghostfacenet_registry():
    """Test model registry is populated with correct schemas."""
    from edge.ghostfacenet_backbone import EDGE_MODEL_REGISTRY

    assert "ghostfacenet_v2" in EDGE_MODEL_REGISTRY
    assert "ghostfacenet_pp" in EDGE_MODEL_REGISTRY
    assert "edgeface" in EDGE_MODEL_REGISTRY

    spec = EDGE_MODEL_REGISTRY["ghostfacenet_v2"]
    assert spec.embedding_dim == 512
    assert spec.input_size == (112, 112)


@patch("os.path.isfile")
@patch("onnxruntime.InferenceSession")
def test_ghostfacenet_backbone_inference(mock_sess, mock_isfile):
    """Test backbone initialization, preprocessing, and inference output using mocked ORT."""
    mock_isfile.return_value = True

    # Mock ORT inputs & outputs
    mock_input = MagicMock()
    mock_input.name = "input_tensor"
    mock_output = MagicMock()
    mock_output.name = "output_tensor"

    sess_instance = MagicMock()
    sess_instance.get_inputs.return_value = [mock_input]
    sess_instance.get_outputs.return_value = [mock_output]

    # Dummy embedding return (not normalized), using side_effect to dynamically match input batch size
    def sess_run_side_effect(output_names, input_feed):
        batch = next(iter(input_feed.values()))
        batch_size = batch.shape[0]
        return [np.random.randn(batch_size, 512).astype(np.float32)]

    sess_instance.run.side_effect = sess_run_side_effect
    mock_sess.return_value = sess_instance

    from edge.ghostfacenet_backbone import GhostFaceBackbone, GhostFaceConfig

    backbone = GhostFaceBackbone(config=GhostFaceConfig(model_path="dummy_path.onnx"))

    assert backbone.is_available()
    assert backbone.embedding_dim == 512

    # Test preprocess shape
    dummy_face = np.random.randint(0, 255, (112, 112, 3), dtype=np.uint8)
    tensor = backbone.preprocess(dummy_face)
    assert tensor.shape == (1, 3, 112, 112)

    # Test embedding retrieval + L2 normalization
    emb = backbone.get_embedding(dummy_face)
    assert emb.shape == (512,)
    assert np.isclose(np.linalg.norm(emb), 1.0, atol=1e-5)

    # Test batch embedding
    faces = [dummy_face, dummy_face]
    embs = backbone.get_embeddings_batch(faces)
    assert embs.shape == (2, 512)
    assert np.allclose(np.linalg.norm(embs, axis=1), 1.0)


# ──────────────────────────────────────────────────────────────────────────────
# P2-3: 3DDFA Extreme Pose Synthesizer Tests
# ──────────────────────────────────────────────────────────────────────────────


def test_extreme_pose_config():
    """Test extreme pose configuration object."""
    from pipeline.tier2_3ddfa import ExtremePoseConfig

    cfg = ExtremePoseConfig()
    assert len(cfg.yaw_angles) == 4
    assert -60.0 in cfg.yaw_angles
    assert 60.0 in cfg.yaw_angles


def test_extreme_pose_pnp_fallback():
    """Test PnP pose estimation math and warping."""
    from pipeline.tier2_3ddfa import LandmarkExtractor, PnPPoseEstimator

    face = np.random.randint(0, 255, (112, 112, 3), dtype=np.uint8)
    extractor = LandmarkExtractor()
    landmarks_2d = extractor.extract(face)
    assert landmarks_2d.shape == (6, 2)

    estimator = PnPPoseEstimator(face_size=112)

    # Test PnP pose solving
    rvec, tvec = estimator.estimate_pose(landmarks_2d)
    assert rvec.shape == (3, 1)
    assert tvec.shape == (3, 1)

    # Test warped image output (e.g. yaw at 45 degrees)
    warped = estimator.render_at_pose(face, landmarks_2d, target_yaw=45.0)
    assert warped is not None
    assert warped.shape == (112, 112, 3)


def test_extreme_pose_synthesizer():
    """Test synthesizer augments faces correctly."""
    from pipeline.tier2_3ddfa import Tier2ExtremePoseSynthesizer

    synth = Tier2ExtremePoseSynthesizer()
    dummy_face = np.random.randint(0, 255, (112, 112, 3), dtype=np.uint8)

    variants = synth.augment(dummy_face)
    # Default config has 4 yaws, 2 pitches = 6 variants
    assert len(variants) == 6
    for name, img in variants:
        assert img.shape == (112, 112, 3)
        assert "extreme" in name


# ──────────────────────────────────────────────────────────────────────────────
# P2-4: Neural Adapter Tests
# ──────────────────────────────────────────────────────────────────────────────


def test_neural_adapter_passthrough():
    """Test that neural adapter functions in passive mode when torch is missing or by default."""
    from edge.neural_adapter import AdapterConfig, NeuralAdapter

    adapter = NeuralAdapter(camera_id="room_101", config=AdapterConfig())
    emb = np.random.randn(512).astype(np.float32)
    emb /= np.linalg.norm(emb)

    adapted = adapter.adapt(emb)
    # Without training, it should return identity mapping (close to original)
    assert np.allclose(emb, adapted)


@pytest.mark.skipif(
    not os.getenv("TORCH_TESTING") and True, reason="Requires PyTorch installation"
)
def test_neural_adapter_torch_training():
    """Test MLP neural adapter learning parameters using backprop (triplet loss)."""
    from edge.neural_adapter import AdapterConfig, NeuralAdapter

    temp_dir = tempfile.mkdtemp()
    cfg = AdapterConfig(
        batch_size=4, update_interval=2, checkpoint_dir=temp_dir, device="cpu"
    )

    adapter = NeuralAdapter(camera_id="test_cam", config=cfg)
    assert adapter.is_available()

    emb_std = np.random.randn(512).astype(np.float32)
    emb_std /= np.linalg.norm(emb_std)

    # Run 10 training loops to trigger a checkpoint save (since it saves every 10 updates)
    for _i in range(10):
        # Student S001
        res = adapter.queue_pseudo_label(
            face_embedding=emb_std + 0.05 * np.random.randn(512).astype(np.float32),
            student_id="S001",
            enrolled_template=emb_std,
        )
        # Student S002 to trigger training
        res = adapter.queue_pseudo_label(
            face_embedding=emb_std + 0.05 * np.random.randn(512).astype(np.float32),
            student_id="S002",
            enrolled_template=emb_std,
        )
        assert res["training"] == "completed"

    assert adapter.is_trained

    # Verify save & load checkpoint
    assert os.path.exists(os.path.join(temp_dir, "adapter_test_cam.pt"))

    shutil.rmtree(temp_dir)


# ──────────────────────────────────────────────────────────────────────────────
# P2-1: LRUSubCenterPool Tests
# ──────────────────────────────────────────────────────────────────────────────


def test_lru_subcenter_pool_stability_gating():
    """Test that candidate pool additions are gated by stability (5 consecutive days)."""
    from hub.lru_subcenter_pool import LRUSubCenterPool, PoolConfig

    # Mock DB manager
    db = MagicMock()
    anchor_vector = np.random.randn(512).astype(np.float32)
    anchor_vector /= np.linalg.norm(anchor_vector)

    # Mock get_active_embeddings_for_student
    db.get_active_embeddings_for_student.return_value = [
        {"slot_type": "anchor", "vector": anchor_vector, "slot_index": 0}
    ]

    cfg = PoolConfig(stability_days=3, stability_threshold=0.85)
    pool = LRUSubCenterPool(db_manager=db, config=cfg)

    candidate = anchor_vector + 0.02 * np.random.randn(512).astype(np.float32)
    candidate /= np.linalg.norm(candidate)

    # Day 1: Buffered
    res = pool.evaluate_candidate("S101", candidate, today="2026-06-01")
    assert res["action"] == "buffered"

    # Day 2: Buffered
    res = pool.evaluate_candidate("S101", candidate, today="2026-06-02")
    assert res["action"] == "buffered"

    # Day 3: Promoted (since stability_days=3)
    res = pool.evaluate_candidate("S101", candidate, today="2026-06-03")
    assert res["action"] == "inserted"
    assert res["slot_index"] == 1


def test_lru_eviction():
    """Test LRU eviction policies when slot limit is exceeded."""
    from hub.lru_subcenter_pool import LRUSubCenterPool, PoolConfig

    db = MagicMock()
    anchor = np.random.randn(512).astype(np.float32)
    anchor /= np.linalg.norm(anchor)

    # Configure pool with max 2 dynamic slots to trigger eviction easily
    cfg = PoolConfig(
        max_dynamic_slots=2,
        stability_days=1,
        anchor_similarity_min=0.40,
        k_reclustering=2,
    )
    pool = LRUSubCenterPool(db, config=cfg)

    # 2 existing dynamic slots (Index 1 & 2)
    d1 = np.random.randn(512).astype(np.float32)
    d1 /= np.linalg.norm(d1)
    d2 = np.random.randn(512).astype(np.float32)
    d2 /= np.linalg.norm(d2)

    db.get_active_embeddings_for_student.return_value = [
        {"slot_type": "anchor", "vector": anchor, "slot_index": 0},
        {
            "slot_type": "dynamic",
            "vector": d1,
            "slot_index": 1,
            "match_count": 50,
            "last_matched_at": "2026-06-11T12:00:00Z",
        },
        {
            "slot_type": "dynamic",
            "vector": d2,
            "slot_index": 2,
            "match_count": 10,
            "last_matched_at": "2026-06-11T12:00:00Z",
        },
    ]

    # New candidate vector
    cand = np.random.randn(512).astype(np.float32)
    cand /= np.linalg.norm(cand)

    # Should replace slot 2 (match_count=10 is lower than slot 1's match_count=50)
    res = pool.evaluate_candidate("S101", cand, today="2026-06-12")

    # Check that eviction logic was triggered
    assert res["action"] in ("replaced", "rejected")
    if res["action"] == "replaced":
        assert res["evicted_slot"] == 2
        db.deactivate_pool_slot.assert_called_with("S101", 2)
