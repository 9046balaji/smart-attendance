"""
Unit and Integration Tests for Next-Generation Non-Voice AI Features:
- RTMPose Engagement Analyzer
- OR-Tools CP-SAT Timetable Substitution Solver
- TenSEAL Homomorphic Encryption wrappers
"""

import pytest
import numpy as np

from src.vision.engagement import ClassroomEngagementAnalyzer
from app.services.timetable.solver import ORToolsTimetableSolver
from smartclass_common.crypto import (
    init_tenseal_context,
    encrypt_vector_tenseal,
    compute_encrypted_l2_distance,
    SimulatedCKKSVector
)


# =====================================================================
# 1. RTMPose Engagement Analyzer Tests
# =====================================================================

def test_classroom_engagement_analyzer_attentive():
    analyzer = ClassroomEngagementAnalyzer()
    
    # Mock landmarks: Nose aligned centrally between ears, vertical spacing correct
    # Coordinates: [X, Y]
    pose_landmarks = np.zeros((17, 2))
    pose_landmarks[0] = [100.0, 100.0]  # Nose
    pose_landmarks[1] = [95.0, 90.0]    # L_Eye
    pose_landmarks[2] = [105.0, 90.0]   # R_Eye
    pose_landmarks[3] = [80.0, 100.0]   # L_Ear
    pose_landmarks[4] = [120.0, 100.0]  # R_Ear
    pose_landmarks[5] = [70.0, 200.0]   # L_Shoulder
    pose_landmarks[6] = [130.0, 200.0]  # R_Shoulder
    
    res = analyzer.compute_attentiveness(pose_landmarks)
    assert res["verdict"] == "ATTENTIVE"
    assert abs(res["yaw"]) <= 20.0
    assert res["pitch"] <= 15.0


def test_classroom_engagement_analyzer_distracted():
    analyzer = ClassroomEngagementAnalyzer()
    
    # Mock landmarks: Nose turned far right (yaw > 20.0)
    pose_landmarks = np.zeros((17, 2))
    pose_landmarks[0] = [115.0, 100.0]  # Nose (offset right)
    pose_landmarks[1] = [95.0, 90.0]    # L_Eye
    pose_landmarks[2] = [105.0, 90.0]   # R_Eye
    pose_landmarks[3] = [80.0, 100.0]   # L_Ear
    pose_landmarks[4] = [120.0, 100.0]  # R_Ear
    pose_landmarks[5] = [70.0, 200.0]   # L_Shoulder
    pose_landmarks[6] = [130.0, 200.0]  # R_Shoulder

    res = analyzer.compute_attentiveness(pose_landmarks)
    assert res["verdict"] == "DISTRACTED"
    assert abs(res["yaw"]) > 20.0


# =====================================================================
# 2. OR-Tools CP-SAT Solver Tests
# =====================================================================

def test_ortools_solver_optimal_resolution():
    solver = ORToolsTimetableSolver()
    
    affected_slots = [
        {"slot_id": "S1", "duration_min": 60, "subject_code": "CS301"},
        {"slot_id": "S2", "duration_min": 60, "subject_code": "CS301"}
    ]
    
    candidate_faculty = [
        {"faculty_id": "FAC101", "busy_slots": []},  # Free for both
        {"faculty_id": "FAC102", "busy_slots": ["S2"]}  # Busy for slot S2
    ]
    
    weekly_workloads = {"FAC101": 8, "FAC102": 4}
    domain_overlaps = {
        "FAC101": {"CS301": 1.0},
        "FAC102": {"CS301": 1.0}
    }
    
    res = solver.solve_substitution(affected_slots, candidate_faculty, weekly_workloads, domain_overlaps)
    
    assert res["status"] in ("OPTIMAL", "FEASIBLE")
    # Slot S2 must be assigned to FAC101 because FAC102 is busy
    assert res["assignments"]["S2"] == "FAC101"


def test_ortools_solver_infeasible():
    solver = ORToolsTimetableSolver()
    
    affected_slots = [
        {"slot_id": "S1", "duration_min": 60, "subject_code": "CS301"}
    ]
    
    candidate_faculty = [
        {"faculty_id": "FAC101", "busy_slots": ["S1"]}  # Busy during the target slot
    ]
    
    weekly_workloads = {"FAC101": 8}
    domain_overlaps = {"FAC101": {"CS301": 1.0}}
    
    res = solver.solve_substitution(affected_slots, candidate_faculty, weekly_workloads, domain_overlaps)
    assert res["status"] == "INFEASIBLE"


# =====================================================================
# 3. TenSEAL Homomorphic Encryption Tests
# =====================================================================

def test_tenseal_encryption_and_distance():
    context_bytes = init_tenseal_context()
    assert isinstance(context_bytes, bytes)
    
    v1 = [1.0, 2.0, 3.0]
    v2 = [4.0, 5.0, 6.0]
    
    enc_v1 = encrypt_vector_tenseal(v1, context_bytes)
    enc_v2 = encrypt_vector_tenseal(v2, context_bytes)
    
    # Ensure they have square and sum/sub operations
    assert hasattr(enc_v1, "square") or isinstance(enc_v1, SimulatedCKKSVector)
    
    enc_dist = compute_encrypted_l2_distance(enc_v1, enc_v2)
    
    # Decrypt and verify matching distance: (1-4)^2 + (2-5)^2 + (3-6)^2 = 9 + 9 + 9 = 27.0
    if hasattr(enc_dist, "decrypt"):
        decrypted_val = enc_dist.decrypt()
        if isinstance(decrypted_val, list):
            decrypted_val = decrypted_val[0]
    else:
        decrypted_val = enc_dist
        
    assert abs(decrypted_val - 27.0) < 1e-3
