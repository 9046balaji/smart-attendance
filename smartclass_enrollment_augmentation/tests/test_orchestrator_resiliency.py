import csv
import os
from unittest.mock import MagicMock, patch

import numpy as np
from pipeline.checkpoint_manager import CheckpointManager
from pipeline.orchestrator import (
    EnrollmentOrchestrator,
    QualityRejectionError,
    _ManualReviewQueue,
)


@patch("pipeline.orchestrator.FacePreprocessor")
@patch("pipeline.orchestrator.IdentityValidator")
@patch("pipeline.orchestrator.CVLFaceValidator")
def test_manual_review_queue_writes_csv(mock_cvl, mock_validator, mock_preproc, tmp_path):
    """Verify _ManualReviewQueue appends entries correctly."""
    review_q = _ManualReviewQueue(str(tmp_path))

    student = {
        "student_id": "STU_REV",
        "name": "Jane Doe",
        "roll_number": "R_REV",
        "photo_path": "jane.jpg"
    }

    review_q.add(student, "low_confidence_spoof")
    review_q.close()

    assert review_q.count == 1
    assert os.path.exists(review_q.path)

    with open(review_q.path, newline="", encoding="utf-8") as f:
        reader = list(csv.reader(f))
        assert len(reader) == 2  # header + row
        assert reader[1][0] == "STU_REV"
        assert reader[1][4] == "low_confidence_spoof"

@patch("pipeline.orchestrator.FacePreprocessor")
@patch("pipeline.orchestrator.IdentityValidator")
@patch("pipeline.orchestrator.CVLFaceValidator")
@patch("pipeline.orchestrator.compute_image_hash")
def test_orchestrator_database_resiliency(mock_hash, mock_cvl, mock_validator, mock_preproc, tmp_config):
    """Verify orchestrator logs database dual-write errors without interrupting the chunk processing."""
    mock_hash.return_value = "dummyhash"

    # Instantiation of Orchestrator
    orchestrator = EnrollmentOrchestrator(tmp_config)

    # Enable a mocked database
    db_mock = MagicMock()
    db_mock.enroll_student.side_effect = Exception("Connection Refused")
    orchestrator._db = db_mock

    # Mock preprocessor
    mock_pre = MagicMock()
    mock_pre.preprocess.return_value = MagicMock()
    orchestrator.preprocessor = mock_pre

    # Mock validators
    mock_val = MagicMock()

    # Mock get_embeddings_batch using a side_effect that returns a correctly-sized array
    def get_embs_batch_side_effect(faces_list):
        return np.random.randn(len(faces_list), 512).astype(np.float32)

    mock_val.get_embeddings_batch.side_effect = get_embs_batch_side_effect

    # Mock get_embedding to return a normalized 512-dim array
    mock_emb = np.random.randn(512).astype(np.float32)
    mock_emb /= np.linalg.norm(mock_emb)
    mock_val.get_embedding.return_value = mock_emb
    mock_val.threshold = 0.35
    orchestrator.validator = mock_val

    mock_cvl_val = MagicMock()
    mock_cvl_val.is_available.return_value = False
    orchestrator.cvlface_validator = mock_cvl_val

    # Run enroll_chunk
    chunk = [{
        "student_id": "STU_DB_FAIL",
        "name": "David",
        "roll_number": "R123",
        "photo_path": "dave.jpg",
        "branch": "CSE",
        "year": "2026",
        "section": "A",
        "dob": "2000-01-01"
    }]

    # Preprocessor output mock setup
    mock_pre.preprocess.return_value.aligned_face = np.zeros((112, 112, 3), dtype=np.uint8)
    mock_pre.preprocess.return_value.quality.status = "PASS"
    mock_pre.preprocess.return_value.quality.confidence = 0.98

    # We mock safe_imread so it returns a face array
    with patch("pipeline.orchestrator.safe_imread") as mock_imread:
        mock_imread.return_value = np.zeros((112, 112, 3), dtype=np.uint8)
        orchestrator._enroll_chunk(
            chunk=chunk,
            min_variants=1,
            save_variants_dir=None,
            review_queue=MagicMock()
        )

    # Database write should be attempted and throw, increments failed_other
    assert db_mock.enroll_student.called
    assert orchestrator.stats["failed_other"] == 1
    assert orchestrator.stats["enrolled"] == 0

@patch("pipeline.orchestrator.FacePreprocessor")
@patch("pipeline.orchestrator.IdentityValidator")
@patch("pipeline.orchestrator.CVLFaceValidator")
def test_checkpoint_recovery_workflow(mock_cvl, mock_validator, mock_preproc, tmp_config, tmp_path):
    """Verify orchestrator recovers and resumes processing from saved checkpoints."""
    checkpoint_mgr = CheckpointManager(str(tmp_path), checkpoint_every=1)

    import faiss
    index = faiss.IndexFlatIP(512)
    student_map = {"0": {"student_id": "STU_CHECKPOINT"}}
    stats = {"total": 1, "enrolled": 1}

    # Save checkpoint
    checkpoint_mgr.save_checkpoint(
        last_student_index=0,
        faiss_index=index,
        student_map=student_map,
        stats=stats
    )

    assert checkpoint_mgr.should_checkpoint(1) is True

    # Load checkpoint
    loaded = checkpoint_mgr.load_checkpoint()
    assert loaded is not None

    last_student_index, _loaded_index, loaded_map, loaded_stats = loaded
    assert last_student_index == 0
    assert loaded_stats["enrolled"] == 1
    assert loaded_map["0"]["student_id"] == "STU_CHECKPOINT"

    # Clear checkpoint
    checkpoint_mgr.clear_checkpoint()
    assert checkpoint_mgr.load_checkpoint() is None


# ──────────────────────────────────────────────────────────────────────────────
# FAILED STUDENTS MUST REACH THE OPERATOR-FACING QUEUE
# ──────────────────────────────────────────────────────────────────────────────


def _failing_orchestrator(tmp_config, exc):
    """Orchestrator whose preprocessor always raises `exc`."""
    orch = EnrollmentOrchestrator(tmp_config)
    orch._db = None

    mock_pre = MagicMock()
    mock_pre.preprocess.side_effect = exc
    orch.preprocessor = mock_pre

    mock_cvl_val = MagicMock()
    mock_cvl_val.is_available.return_value = False
    orch.cvlface_validator = mock_cvl_val
    return orch


def _student(sid="STU_FAIL"):
    return {
        "student_id": sid,
        "name": "Failing Student",
        "roll_number": "R001",
        "photo_path": "missing.jpg",
        "branch": "AIML",
        "year": 3,
        "section": "A",
        "dob": "",
    }


def _queue_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@patch("pipeline.orchestrator.FacePreprocessor")
@patch("pipeline.orchestrator.IdentityValidator")
@patch("pipeline.orchestrator.CVLFaceValidator")
@patch("pipeline.orchestrator.compute_image_hash")
@patch("pipeline.orchestrator.safe_imread")
def test_detection_failure_is_queued_for_review(
    mock_imread, mock_hash, mock_cvl, mock_validator, mock_preproc, tmp_config, tmp_path
):
    """A student whose face cannot be detected must be named for the operator.

    The audit log pseudonymises student ids, so without this the 23 students
    that failed a real 360-student run were unrecoverable — the operator had
    no way to learn who needed re-photographing.
    """
    mock_hash.return_value = "dummyhash"
    # The image never reaches disk in a unit test; the failure under test
    # is raised by the preprocessor, not by file I/O.
    mock_imread.return_value = MagicMock()
    orch = _failing_orchestrator(tmp_config, ValueError("No face detected"))

    queue = _ManualReviewQueue(str(tmp_path))
    orch._enroll_chunk([_student()], min_variants=10, save_variants_dir=None, review_queue=queue)
    queue.close()

    rows = _queue_rows(queue.path)
    assert len(rows) == 1
    assert rows[0]["student_id"] == "STU_FAIL"
    assert rows[0]["reason"].startswith("detection_failed:")
    assert orch.stats["failed_detection"] == 1


@patch("pipeline.orchestrator.FacePreprocessor")
@patch("pipeline.orchestrator.IdentityValidator")
@patch("pipeline.orchestrator.CVLFaceValidator")
@patch("pipeline.orchestrator.compute_image_hash")
@patch("pipeline.orchestrator.safe_imread")
def test_quality_rejection_is_queued_for_review(
    mock_imread, mock_hash, mock_cvl, mock_validator, mock_preproc, tmp_config, tmp_path
):
    mock_hash.return_value = "dummyhash"
    # The image never reaches disk in a unit test; the failure under test
    # is raised by the preprocessor, not by file I/O.
    mock_imread.return_value = MagicMock()
    orch = _failing_orchestrator(tmp_config, QualityRejectionError("blur too high"))

    queue = _ManualReviewQueue(str(tmp_path))
    orch._enroll_chunk([_student("STU_BLUR")], min_variants=10, save_variants_dir=None,
                       review_queue=queue)
    queue.close()

    rows = _queue_rows(queue.path)
    assert len(rows) == 1
    assert rows[0]["student_id"] == "STU_BLUR"
    assert rows[0]["reason"].startswith("source_quality:")


@patch("pipeline.orchestrator.FacePreprocessor")
@patch("pipeline.orchestrator.IdentityValidator")
@patch("pipeline.orchestrator.CVLFaceValidator")
@patch("pipeline.orchestrator.compute_image_hash")
@patch("pipeline.orchestrator.safe_imread")
def test_unexpected_error_is_queued_for_review(
    mock_imread, mock_hash, mock_cvl, mock_validator, mock_preproc, tmp_config, tmp_path
):
    mock_hash.return_value = "dummyhash"
    # The image never reaches disk in a unit test; the failure under test
    # is raised by the preprocessor, not by file I/O.
    mock_imread.return_value = MagicMock()
    orch = _failing_orchestrator(tmp_config, RuntimeError("cuda oom"))

    queue = _ManualReviewQueue(str(tmp_path))
    orch._enroll_chunk([_student("STU_OOM")], min_variants=10, save_variants_dir=None,
                       review_queue=queue)
    queue.close()

    rows = _queue_rows(queue.path)
    assert len(rows) == 1
    assert rows[0]["reason"].startswith("unexpected_error: RuntimeError")
    assert orch.stats["failed_other"] == 1


@patch("pipeline.orchestrator.FacePreprocessor")
@patch("pipeline.orchestrator.IdentityValidator")
@patch("pipeline.orchestrator.CVLFaceValidator")
@patch("pipeline.orchestrator.compute_image_hash")
@patch("pipeline.orchestrator.safe_imread")
def test_every_failed_student_appears_exactly_once(
    mock_imread, mock_hash, mock_cvl, mock_validator, mock_preproc, tmp_config, tmp_path
):
    """Queue row count must reconcile with the failure counters."""
    mock_hash.return_value = "dummyhash"
    # The image never reaches disk in a unit test; the failure under test
    # is raised by the preprocessor, not by file I/O.
    mock_imread.return_value = MagicMock()
    orch = _failing_orchestrator(tmp_config, ValueError("No face detected"))

    chunk = [_student(f"STU_{i:02d}") for i in range(5)]
    queue = _ManualReviewQueue(str(tmp_path))
    orch._enroll_chunk(chunk, min_variants=10, save_variants_dir=None, review_queue=queue)
    queue.close()

    rows = _queue_rows(queue.path)
    assert len(rows) == 5
    assert {r["student_id"] for r in rows} == {f"STU_{i:02d}" for i in range(5)}
    assert orch.stats["failed_detection"] == 5
