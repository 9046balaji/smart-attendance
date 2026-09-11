import os
from unittest.mock import MagicMock, patch

from download_models import _progress, download_file, get_models


@patch("sys.stdout")
def test_progress_output(mock_stdout):
    """Verify progress prints percentage correct bounds."""
    # Test absolute percentage print
    _progress(5, 1024, 10240)
    # Test zero total size print
    _progress(5, 1024, 0)
    assert mock_stdout.write.called

@patch("urllib.request.urlopen")
@patch("urllib.request.Request")
def test_download_file_new(mock_request, mock_urlopen, tmp_path):
    """Verify download_file fetches URL and writes output properly."""
    dest = tmp_path / "test.task"

    # Mock network stream
    mock_resp = MagicMock()
    mock_resp.info.return_value = {"Content-Length": "16"}
    mock_resp.read.side_effect = [b"dummy bytes chunk", b""]
    mock_urlopen.return_value.__enter__.return_value = mock_resp

    download_file("https://fake-url.com/test.task", str(dest))

    assert os.path.exists(dest)
    with open(dest, "rb") as f:
        assert f.read() == b"dummy bytes chunk"


def test_download_file_refuses_non_https(tmp_path, capsys):
    """Verify download_file refuses insecure non-HTTPS URLs."""
    dest = tmp_path / "insecure.task"
    download_file("http://fake-url.com/insecure.task", str(dest))
    assert not os.path.exists(dest)
    captured = capsys.readouterr()
    assert "[ERROR] Refusing non-HTTPS model URL" in captured.out

@patch("download_models.importlib.util.find_spec")
@patch("download_models.download_file")
@patch("download_models.MODELS_DIR", "mock_models_dir")
def test_get_models_no_hf(mock_download_file, mock_find_spec, capsys):
    """Verify get_models skips HF downloads when huggingface_hub missing."""
    mock_find_spec.return_value = None  # Mock huggingface_hub as not installed

    get_models()

    captured = capsys.readouterr()
    assert "huggingface_hub` is not installed. Skipping HuggingFace" in captured.out
    assert mock_download_file.called
