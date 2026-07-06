import json
import threading
import time
import pytest
from unittest.mock import MagicMock, patch, mock_open

from src.core.sync import FaissIndexRef, SyncClient

def test_faiss_index_ref_swap():
    ref = FaissIndexRef(index="old_index", student_map={"1": "Alice"})
    idx, smap = ref.get()
    assert idx == "old_index"
    assert smap == {"1": "Alice"}
    
    ref.swap("new_index", {"2": "Bob"})
    idx, smap = ref.get()
    assert idx == "new_index"
    assert smap == {"2": "Bob"}

@patch("src.core.sync.threading.Thread")
def test_sync_client_start_threads(mock_thread):
    config = {
        "timetable": {"sync_enabled": True},
        "faiss_sync": {"sync_enabled": True, "redis_url": "redis://localhost"}
    }
    
    ref = FaissIndexRef()
    client = SyncClient(config=config, faiss_index_ref=ref)
    
    client.start()
    
    # Verify that three threads were started: timetable, faiss, and pubsub
    assert mock_thread.call_count == 3
    for call in mock_thread.call_args_list:
        _, kwargs = call
        assert kwargs["daemon"] is True
        assert kwargs["name"] in ["timetable-sync", "faiss-sync", "faiss-pubsub"]

@patch("src.core.sync.urllib.request.urlopen")
def test_timetable_sync_loop_success(mock_urlopen):
    # Mock the HTTP response for timetable
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps({"periods": [{"id": 1}], "updated": True}).encode("utf-8")
    mock_urlopen.return_value.__enter__.return_value = mock_response
    
    config = {
        "timetable": {
            "sync_enabled": True,
            "sync_interval_sec": 0.1,  # Fast interval for test
            "sync_url": "http://fake.url"
        }
    }
    
    ref = FaissIndexRef()
    client = SyncClient(config=config, faiss_index_ref=ref)
    
    # Start the client in a real background thread
    client.start()
    
    # Wait for the first tick
    time.sleep(0.2)
    client.stop()
    
    # Verify current schedule was updated
    schedule = client.current_schedule
    assert schedule is not None
    assert schedule["updated"] is True
    assert len(schedule["periods"]) == 1

@patch("src.core.sync.os.makedirs")
@patch("builtins.open", new_callable=mock_open)
@patch("src.core.sync.urllib.request.urlopen")
def test_fetch_faiss_key_success(mock_urlopen, mock_file, mock_makedirs):
    mock_response = MagicMock()
    # 32-byte key hex
    fake_key_hex = "a" * 64
    mock_response.read.return_value = json.dumps({"key": fake_key_hex}).encode("utf-8")
    mock_urlopen.return_value.__enter__.return_value = mock_response
    
    client = SyncClient({}, FaissIndexRef())
    key_path = client._fetch_and_store_faiss_key("http://fake.key.url")
    
    assert key_path is not None
    assert "faiss.key" in key_path
    
    # Verify file was written
    mock_file.assert_called_once_with(key_path, "wb")
    handle = mock_file()
    handle.write.assert_called_once()
    written_bytes = handle.write.call_args[0][0]
    assert len(written_bytes) == 32
