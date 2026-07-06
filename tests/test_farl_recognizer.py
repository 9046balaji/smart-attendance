import os
from unittest.mock import MagicMock, patch
import numpy as np
import pytest

from src.recognition.farl import FaRLRecognizer

def test_farl_recognizer_fallback_mode():
    """Verify FaRLRecognizer fallback behavior when the model file is missing."""
    recognizer = FaRLRecognizer(model_path="nonexistent_farl.onnx", session_opts={})
    assert recognizer.is_available is False
    
    # Preprocessing test
    crop = np.zeros((112, 112, 3), dtype=np.uint8)
    emb = recognizer.get_embedding(crop)
    
    assert emb.shape == (512,)
    assert np.all(emb == 0.0)
    
    # Batch embeddings fallback test
    embs = recognizer.get_embeddings_batch([crop, crop])
    assert embs.shape == (2, 512)
    assert np.all(embs == 0.0)

@patch("src.recognition.farl._build_ort_session")
@patch("os.path.exists")
def test_farl_recognizer_happy_path(mock_exists, mock_build_ort):
    """Verify preprocess, inference, and L2 normalization logic on happy path."""
    mock_exists.return_value = True
    
    # Mock ONNX Session and its returned runs
    mock_session = MagicMock()
    mock_build_ort.return_value = mock_session
    
    # Mock inputs/outputs node names
    input_node = MagicMock()
    input_node.name = "input_node_name"
    mock_session.get_inputs.return_value = [input_node]
    
    output_node = MagicMock()
    output_node.name = "output_node_name"
    mock_session.get_outputs.return_value = [output_node]
    
    # Return non-normalized raw vector
    raw_vector = np.ones((1, 512), dtype=np.float32) * 5.0 # norm of flat is sqrt(512 * 25)
    mock_session.run.return_value = [raw_vector]
    
    recognizer = FaRLRecognizer(model_path="dummy_farl.onnx", session_opts={})
    assert recognizer.is_available is True
    
    crop = np.random.randint(0, 255, (112, 112, 3), dtype=np.uint8)
    emb = recognizer.get_embedding(crop)
    
    # Check shape
    assert emb.shape == (512,)
    # Check L2 normalization
    norm = np.linalg.norm(emb)
    assert np.allclose(norm, 1.0, atol=1e-5)
    
    # Verify preprocessed inputs NCHW shape
    assert mock_session.run.called
    run_args = mock_session.run.call_args[0]
    # run_args[0] should be output nodes list, run_args[1] should be feed_dict
    assert run_args[0] == ["output_node_name"]
    feed_dict = run_args[1]
    assert "input_node_name" in feed_dict
    preprocessed_tensor = feed_dict["input_node_name"]
    assert preprocessed_tensor.shape == (1, 3, 112, 112)
    # Range should be within [-1.0, 1.0]
    assert np.all(preprocessed_tensor >= -1.0)
    assert np.all(preprocessed_tensor <= 1.0)
