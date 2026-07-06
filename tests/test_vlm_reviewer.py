import os
import queue
import threading
import time
from unittest.mock import MagicMock, patch
import numpy as np
import pytest

from src.decision.vlm_reviewer import VLMReviewer, VLMResult

def test_vlm_reviewer_fallback_mode(tmp_path):
    """Verify that VLMReviewer handles missing model path and falls back gracefully."""
    nonexistent_dir = str(tmp_path / "nonexistent_model_path")
    reviewer = VLMReviewer(model_dir=nonexistent_dir, max_queue_size=5)
    
    # Verify starting and fallback state
    reviewer.start()
    assert reviewer._model is None
    assert reviewer._tokenizer is None
    
    crop = np.zeros((112, 112, 3), dtype=np.uint8)
    
    callback_called = threading.Event()
    received_result = None
    
    def on_result(track_id, result):
        nonlocal received_result
        received_result = result
        callback_called.set()
        
    # Submit job
    submitted = reviewer.submit(
        track_id=101,
        crop=crop,
        enrolled_path="enrolled.jpg",
        top_student_id="STU101",
        callback=on_result
    )
    assert submitted is True
    
    # Wait for background thread callback
    assert callback_called.wait(timeout=2.0)
    assert received_result is not None
    assert received_result.track_id == 101
    assert received_result.outcome == "unavailable"
    assert received_result.confidence == 0.0
    assert "model not loaded" in received_result.reasoning
    
    reviewer.stop()

def test_vlm_reviewer_queue_saturation():
    """Verify that submit returns False when the request queue is saturated."""
    # Create reviewer but do NOT start the background thread
    reviewer = VLMReviewer(model_dir="nonexistent", max_queue_size=2)
    
    crop = np.zeros((112, 112, 3), dtype=np.uint8)
    dummy_cb = lambda t_id, res: None
    
    # Submit 2 items (fill the queue of size 2)
    assert reviewer.submit(1, crop, "p1.jpg", "S1", dummy_cb) is True
    assert reviewer.submit(2, crop, "p2.jpg", "S2", dummy_cb) is True
    
    # 3rd submit should fail because queue is full (size 2) and thread is not draining it
    assert reviewer.submit(3, crop, "p3.jpg", "S3", dummy_cb) is False

@patch("src.decision.vlm_reviewer._load_internvl2")
@patch("src.decision.vlm_reviewer._run_vlm_inference")
def test_vlm_reviewer_happy_path(mock_run_inference, mock_load_vlm, tmp_path):
    """Verify that VLMReviewer runs model inference and maps outcomes correctly."""
    # Setup load mock
    mock_model = MagicMock()
    mock_tokenizer = MagicMock()
    mock_load_vlm.return_value = (mock_model, mock_tokenizer)
    
    # Setup inference mock to return a simulated SAME HIGH response
    mock_run_inference.return_value = ("same", 0.90, "SAME HIGH — confident match")
    
    reviewer = VLMReviewer(model_dir=str(tmp_path), max_queue_size=5)
    reviewer.start()
    
    assert reviewer._model is not None
    assert reviewer._tokenizer is not None
    
    crop = np.zeros((112, 112, 3), dtype=np.uint8)
    callback_called = threading.Event()
    received_result = None
    
    def on_result(track_id, result):
        nonlocal received_result
        received_result = result
        callback_called.set()
        
    submitted = reviewer.submit(
        track_id=202,
        crop=crop,
        enrolled_path="enrolled.jpg",
        top_student_id="STU202",
        callback=on_result
    )
    assert submitted is True
    
    assert callback_called.wait(timeout=2.0)
    assert received_result is not None
    assert received_result.track_id == 202
    assert received_result.outcome == "same"
    assert received_result.confidence == 0.90
    assert "SAME HIGH" in received_result.reasoning
    
    reviewer.stop()
