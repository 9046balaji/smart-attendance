import os
import asyncio
import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from pathlib import Path
from PIL import Image

from app.ai.agent.scheduler import start_reaper_loop
from app.ai.agent.recovery import recover_orphaned_jobs
from app.ai.utils.validators import validate_safe_path, sanitize_string_input
from app.ai.utils.sanitizer import sanitize_agent_output, parse_verdict
from app.ai.models.llm_client import RetryableModel, get_llm_model, token_tracker
from app.ai.tools.enrollment.macro_tools import ProcessSingleStudentTool
from app.ai.tools.reporting.macro_quality import RunAllQualityChecksTool


# ── Test Path Traversal Guards ───────────────────────────────────────────────

def test_validate_safe_path(tmp_path):
    # Set allowed roots to temporary path
    with patch("app.ai.utils.validators.get_allowed_roots", return_value=[tmp_path.resolve()]):
        safe_file = tmp_path / "valid.csv"
        safe_file.write_text("dummy")
        
        # Should succeed
        res = validate_safe_path(str(safe_file))
        assert res.resolve() == safe_file.resolve()
        
        # Path traversal should raise ValueError
        with pytest.raises(ValueError, match="Path traversal blocked"):
            validate_safe_path(str(tmp_path / "../outside.csv"))

        # Empty/invalid path should raise ValueError
        with pytest.raises(ValueError):
            validate_safe_path("")
        with pytest.raises(ValueError):
            validate_safe_path("  ")
        with pytest.raises(ValueError):
            validate_safe_path("valid.csv; rm -rf")


def test_sanitize_string_input():
    assert sanitize_string_input(" hello\x00world ") == "helloworld"
    assert sanitize_string_input("a" * 2000, max_length=10) == "a" * 10


# ── Test Output Sanitization and Verdict Parsing ──────────────────────────────

def test_sanitize_agent_output():
    dirty = "<div>Hello <script>alert(1)</script> <a href='javascript:void(0)'>link</a></div>"
    clean = sanitize_agent_output(dirty)
    assert "<div" not in clean
    assert "<script" not in clean
    assert "[BLOCKED]" in clean


def test_parse_verdict():
    # Ambiguous contains NOT ACCEPTED -> should not parse as ACCEPTED
    assert parse_verdict("Result: The photo is NOT ACCEPTED") == "REJECTED"
    assert parse_verdict("Verdict: ACCEPTED. All clean.") == "ACCEPTED"
    assert parse_verdict("Decision: NEEDS IMPROVEMENT because of blur.") == "NEEDS IMPROVEMENT"
    assert parse_verdict("This is just some random text.") == "INCONCLUSIVE"


# ── Test LLM Client Retry & Caching & Token Tracking ──────────────────────────

def test_retryable_model():
    mock_model = MagicMock()
    # First two raise overloaded/timeout error, third succeeds
    mock_model.side_effect = [
        Exception("HuggingFace overloaded (503)"),
        Exception("HTTP Error 429: Too Many Requests"),
        "SuccessResponse"
    ]
    
    retry_model = RetryableModel(mock_model, max_retries=3, base_delay=0.01)
    res = retry_model("test prompt")
    
    assert res == "SuccessResponse"
    assert mock_model.call_count == 3


def test_llm_client_caching():
    # Force mock smolagents imports inside the factory
    with patch("app.ai.models.llm_client._get_cached_model") as mock_cache_helper:
        get_llm_model("huggingface", api_key="dummy_key", is_vision=False)
        get_llm_model("huggingface", api_key="dummy_key", is_vision=False)
        
        # Helper should be called, caching logic will hit standard functools caching
        assert mock_cache_helper.call_count >= 1


def test_token_tracker():
    token_tracker.record(100, 50)
    stats = token_tracker.get_stats()
    assert stats["prompt_tokens"] >= 100
    assert stats["completion_tokens"] >= 50
    assert stats["total_calls"] >= 1


# ── Test Startup Recovery & Scheduler Reaper ──────────────────────────────────

@pytest.mark.asyncio
async def test_recover_orphaned_jobs():
    mock_db = AsyncMock()
    # Mock return value of execute fetchall
    mock_res = MagicMock()
    mock_res.fetchall.return_value = [("uuid-123",)]
    mock_db.execute.return_value = mock_res
    
    count = await recover_orphaned_jobs(mock_db)
    assert count == 1
    assert mock_db.commit.called


@pytest.mark.asyncio
async def test_reaper_scheduler():
    # Run reaper sweep once by mocking async_session_factory
    with patch("app.core.database.async_session_factory") as mock_session_factory:
        mock_db = AsyncMock()
        mock_session_context = AsyncMock()
        mock_session_context.__aenter__.return_value = mock_db
        mock_session_factory.return_value = mock_session_context
        
        with patch("app.ai.agent.state.reap_timed_out_jobs", new_callable=AsyncMock) as mock_reap:
            mock_reap.return_value = 5
            
            # Start reaper loop and cancel it early so it doesn't run forever
            task = asyncio.create_task(start_reaper_loop(interval_seconds=0.01))
            await asyncio.sleep(0.05)
            task.cancel()
            
            assert mock_reap.called


# ── Test Macro Tools ──────────────────────────────────────────────────────────

def test_run_all_quality_checks_tool(tmp_path):
    photo = tmp_path / "test.jpg"
    img = Image.new("RGB", (640, 480), color="red")
    img.save(photo)
    
    # We patch forward with a real helper function having matching signature to keep inspect.signature happy
    def mock_forward(self, image):
        return "[PASS] OK"
        
    with patch("app.ai.tools.reporting.quality_tools.ImageResolutionTool.forward", new=mock_forward), \
         patch("app.ai.tools.reporting.quality_tools.FaceDetectionTool.forward", new=mock_forward), \
         patch("app.ai.tools.reporting.quality_tools.BlurDetectionTool.forward", new=mock_forward), \
         patch("app.ai.tools.reporting.quality_tools.BrightnessCheckTool.forward", new=mock_forward), \
         patch("app.ai.tools.reporting.quality_tools.PoseEstimationTool.forward", new=mock_forward), \
         patch("app.ai.tools.reporting.quality_tools.OcclusionCheckTool.forward", new=mock_forward), \
         patch("app.ai.utils.validators.get_allowed_roots", return_value=[tmp_path.resolve()]):
             
        tool = RunAllQualityChecksTool()
        report = tool.forward(str(photo))
        assert "VERDICT: ACCEPTED" in report
        assert "detailed quality metrics" in report.lower()


def test_process_single_student_tool(tmp_path):
    photo = tmp_path / "student.jpg"
    img = Image.new("RGB", (640, 480), color="blue")
    img.save(photo)
    
    with patch("app.ai.tools.enrollment.enrollment_pipeline.EnrollmentPipeline.enroll_student") as mock_enroll, \
         patch("app.ai.utils.validators.get_allowed_roots", return_value=[tmp_path.resolve()]):
             
        mock_result = MagicMock()
        mock_result.success = True
        mock_result.stage = "verification"
        mock_result.message = "Successfully registered student"
        mock_result.aligned_face_path = "/data/aligned.jpg"
        mock_result.embedding_path = "/data/embed.bin"
        mock_enroll.return_value = mock_result
        
        tool = ProcessSingleStudentTool()
        report = tool.forward(photo_path=str(photo), student_id="student123")
        assert "SUCCESS" in report
        assert "student123" in report
