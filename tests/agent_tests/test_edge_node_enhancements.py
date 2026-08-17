"""
Unit and Integration Tests for Next-Gen Edge Vision Enhancements:
- OTA Index Manager with Atomic Auto-Rollback
- Ed25519 Hardware Device Attestation Signer
- Cross-Camera Re-ID & Spatial Track Fusion Engine
"""

import pytest
from pathlib import Path
from src.core.ota_index_manager import OTAIndexManager
from src.core.attestation import DeviceAttestationSigner
from src.tracking.multi_cam_fusion import CrossCameraTrackFusionEngine


def test_ota_index_manager_rollback_on_corrupt(tmp_path):
    manager = OTAIndexManager(index_dir=str(tmp_path))
    
    # Write invalid bytes as new index payload
    success, msg = manager.update_index_atomically(b"INVALID_FAISS_BYTES", expected_sha256=None)
    assert success is False
    assert "sanity check failed" in msg or "Checksum" in msg or "failed" in msg.lower()


def test_device_attestation_signer():
    signer = DeviceAttestationSigner(node_id="EDGE_CAM_101")
    payload = {"event": "ATTENDANCE_DETECTED", "student_id": "STD_1001"}
    
    signed = signer.sign_payload(payload)
    assert signed["node_id"] == "EDGE_CAM_101"
    assert "attestation_sig" in signed
    assert "attestation_pubkey" in signed


def test_cross_camera_track_fusion():
    fusion = CrossCameraTrackFusionEngine(similarity_threshold=0.80)
    
    vec1 = [0.1] * 128
    vec2 = [0.1] * 128  # Identical vector from camera 2
    
    gid1 = fusion.register_track(camera_id="cam_01", local_track_id=10, feature_vector=vec1, timestamp=100.0)
    gid2 = fusion.register_track(camera_id="cam_02", local_track_id=25, feature_vector=vec2, timestamp=101.0)
    
    # Global track IDs must merge
    assert gid1 == gid2
    assert "GLOBAL_TRK_" in gid1
