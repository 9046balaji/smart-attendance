import io
import logging
import os
import time

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from PIL import Image
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.audit import write_audit_log
from app.core.security import require_role
from app.core.config import settings
from app.core.database import get_db
from app.ai.tool_registry import check_tool_permission
from app.ai.tools.reporting.quality_tools import (
    BlurDetectionTool,
    BrightnessCheckTool,
    FaceDetectionTool,
    ImageResolutionTool,
    OcclusionCheckTool,
    PoseEstimationTool,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Agents"])

class PhotoQualityResponse(BaseModel):
    verdict: str
    feedback: str
    raw_metrics: dict

def create_quality_agent(api_key=None, model_provider="local"):
    """Create the smolagents quality agent."""
    try:
        from smolagents import InferenceClientModel, OpenAIServerModel, ToolCallingAgent
    except ImportError:
        logger.error("smolagents not installed. Please install smolagents.")
        raise HTTPException(status_code=500, detail="Agent framework not installed")

    tools = [
        FaceDetectionTool(),
        BlurDetectionTool(),
        BrightnessCheckTool(),
        PoseEstimationTool(),
        OcclusionCheckTool(),
        ImageResolutionTool(),
    ]

    if model_provider == "openai" and api_key:
        model = OpenAIServerModel(model_id="gpt-4o", api_key=api_key)
    else:
        # Default to local HuggingFace inference or API
        model = InferenceClientModel(
            model_id="Qwen/Qwen2.5-VL-7B-Instruct",
            token=api_key or os.environ.get("HF_TOKEN"),
        )

    agent = ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=12,
        instructions="""You are the Photo Quality Verification Agent for a Smart Attendance System.
Your job is to evaluate student-uploaded enrollment photos and determine if they are suitable for face recognition.

You MUST use ALL your tools to perform a complete analysis:
1. check_resolution
2. detect_faces
3. check_blur
4. check_lighting
5. check_pose
6. check_occlusion

After running all checks, provide a FINAL VERDICT:
- ACCEPTED: Photo meets all requirements
- NEEDS IMPROVEMENT: Photo is borderline - list what to fix
- REJECTED: Photo is not suitable - explain clearly what's wrong and how to fix it

Format your response clearly. End your response with exactly one of the verdict keywords in all caps.""",
    )
    return agent

@router.post("/api/v1/agent/photo-quality", response_model=PhotoQualityResponse)
async def analyze_photo_quality(
    file: UploadFile = File(...),
    current_user=Depends(require_role("superadmin", "admin", "student")),
    db: AsyncSession = Depends(get_db),
):
    """
    Agent endpoint: Upload a photo and let the AI Agent run quality checks
    and generate natural language feedback.
    """
    check_tool_permission("validate_photo", current_user["role"])

    if not file.content_type.startswith("image/"):
        raise HTTPException(400, "File must be an image")

    try:
        content = await file.read()
        image = Image.open(io.BytesIO(content)).convert("RGB")
    except Exception as e:
        raise HTTPException(400, f"Invalid image file: {e}")

    # Fallback to rule-based if no LLM token is available
    hf_token = os.environ.get("HF_TOKEN", "")
    openai_key = os.environ.get("OPENAI_API_KEY", "")
    t0 = time.monotonic()

    if not hf_token and not openai_key:
        logger.warning("No LLM API keys found. Falling back to rule-based analysis.")
        result = run_rule_based_quality(image)
        await write_audit_log(
            db,
            user_id=current_user["id"],
            role=current_user["role"],
            agent="photo_quality",
            tool_called="rule_based_fallback",
            args={"filename": "[IMAGE: " + (file.filename or "upload") + "]"},
            duration_ms=int((time.monotonic() - t0) * 1000),
            result_status="SUCCESS",
            result_summary=result.verdict,
        )
        return result

    # Run full LLM agent
    try:
        api_key = openai_key if openai_key else hf_token
        provider = "openai" if openai_key else "huggingface"
        
        agent = create_quality_agent(api_key=api_key, model_provider=provider)
        
        # We need to pass the image to the agent
        result = agent.run(
            task=(
                "Analyze this student enrollment photo. "
                "Run ALL quality checks (resolution, face detection, blur, lighting, pose, occlusion) "
                "and provide a detailed report with a final ACCEPT/REJECT verdict."
            ),
            images=[image],
        )
        
        duration_ms = int((time.monotonic() - t0) * 1000)
        verdict = "REJECTED"
        if "ACCEPTED" in result.upper():
            verdict = "ACCEPTED"
        elif "NEEDS IMPROVEMENT" in result.upper():
            verdict = "NEEDS IMPROVEMENT"

        await write_audit_log(
            db,
            user_id=current_user["id"],
            role=current_user["role"],
            agent="photo_quality",
            tool_called="VisionLLM",
            args={"filename": "[IMAGE: " + (file.filename or "upload") + "]"},
            duration_ms=duration_ms,
            result_status="SUCCESS",
            result_summary=verdict,
        )
        return PhotoQualityResponse(
            verdict=verdict,
            feedback=result,
            raw_metrics={"mode": "llm"}
        )
        
    except Exception as e:
        logger.error("Agent analysis failed: %s", e)
        # Fallback to rule-based if agent crashes
        result = run_rule_based_quality(image)
        await write_audit_log(
            db,
            user_id=current_user["id"],
            role=current_user["role"],
            agent="photo_quality",
            tool_called="rule_based_fallback",
            args={"filename": "[IMAGE: " + (file.filename or "upload") + "]"},
            duration_ms=int((time.monotonic() - t0) * 1000),
            result_status="FALLBACK",
            result_summary=result.verdict,
        )
        return result

def run_rule_based_quality(image: Image.Image) -> PhotoQualityResponse:
    """Fallback method that runs the tools directly without an LLM."""
    try:
        res_tool = ImageResolutionTool()
        face_tool = FaceDetectionTool()
        face_tool.setup()
        blur_tool = BlurDetectionTool()
        bright_tool = BrightnessCheckTool()
        
        metrics = {
            "resolution": res_tool.forward(image),
            "face": face_tool.forward(image),
            "blur": blur_tool.forward(image),
            "brightness": bright_tool.forward(image)
        }
        
        # Basic logic
        verdict = "ACCEPTED"
        issues = []
        
        if "FAIL" in metrics["resolution"]:
            verdict = "REJECTED"
            issues.append(metrics["resolution"])
            
        if "1 face" not in metrics["face"].lower():
            verdict = "REJECTED"
            issues.append(metrics["face"])
            
        if "FAIL" in metrics["blur"]:
            verdict = "REJECTED"
            issues.append(metrics["blur"])
            
        if "FAIL" in metrics["brightness"]:
            verdict = "REJECTED"
            issues.append(metrics["brightness"])
            
        feedback = "Your photo looks good!" if verdict == "ACCEPTED" else "Please fix the following issues:\n" + "\n".join(issues)
        
        return PhotoQualityResponse(
            verdict=verdict,
            feedback=feedback,
            raw_metrics=metrics
        )
    except Exception as e:
        raise HTTPException(500, f"Analysis failed: {e}")
