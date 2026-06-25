"""
Smart Attendance System - Face Quality Verification Agent
=========================================================
An AI agent that evaluates student uploaded photos and provides
detailed feedback on whether they are suitable for face recognition.

Architecture:
- smolagents ToolCallingAgent with vision LLM backbone
- Custom tools for: face detection, blur, lighting, pose, occlusion, resolution
- Gradio UI for student uploads

For 15,000 students college deployment:
- Enrollment: Students upload photos -> Agent verifies quality -> Store embeddings
- Recognition: CCTV/Mobile capture -> FAISS search -> Mark attendance
"""

import os
import sys
from pathlib import Path

import gradio as gr
import numpy as np
from PIL import Image

# Add project root to path for smartclass_common imports
sys.path.append(str(Path(__file__).parent.parent))
from smartclass_common.logging import setup_agent_logging

__version__ = "1.1.0"

# Initialize centralized logging
logger = setup_agent_logging("face-quality-agent")

from tools import (
    BlurDetectionTool,
    BrightnessCheckTool,
    FaceDetectionTool,
    ImageResolutionTool,
    OcclusionCheckTool,
    PoseEstimationTool,
)

# ============================================================
# OPTION 1: smolagents-based Agent (requires LLM API key)
# ============================================================


def create_agent(api_key=None, model_provider="huggingface"):
    """Create the face quality verification agent using smolagents."""
    from smolagents import InferenceClientModel, OpenAIServerModel, ToolCallingAgent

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
        model = InferenceClientModel(
            model_id="Qwen/Qwen2.5-VL-7B-Instruct",
            token=api_key or os.environ.get("HF_TOKEN"),
        )

    agent = ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=12,
        instructions="""You are the Photo Quality Verification Agent for a Smart Attendance System 
at a college with 15,000 students. Your job is to evaluate student-uploaded enrollment photos 
and determine if they are suitable for face recognition.

You MUST use ALL your tools to perform a complete analysis:
1. check_resolution - Verify image resolution is adequate
2. detect_faces - Ensure exactly one face is detected and properly framed
3. check_blur - Verify the image is sharp enough
4. check_lighting - Verify lighting conditions
5. check_pose - Verify the student is facing the camera
6. check_occlusion - Check for sunglasses, masks, or other obstructions

After running all checks, provide a FINAL VERDICT:
- ACCEPTED: Photo meets all requirements for face recognition enrollment
- NEEDS IMPROVEMENT: Photo is borderline - list what to fix
- REJECTED: Photo is not suitable - explain clearly what's wrong and how to fix it

Always be helpful and give specific, actionable feedback to the student.
Format your response clearly with sections for each check and a summary at the end.""",
    )
    return agent


def run_agent_analysis(image, api_key=None, model_provider="huggingface"):
    """Run the full agent analysis on an uploaded image."""
    if image is None:
        return "Please upload an image first."

    try:
        agent = create_agent(api_key=api_key, model_provider=model_provider)
        result = agent.run(
            task=(
                "Analyze this student enrollment photo for our face recognition attendance system. "
                "Run ALL quality checks (resolution, face detection, blur, lighting, pose, occlusion) "
                "and provide a detailed report with a final ACCEPT/REJECT verdict."
            ),
            images=[image],
        )
        return result
    except Exception as e:
        return f"Agent error: {e!s}\n\nTry using the standalone analysis mode instead."


# ============================================================
# OPTION 2: Standalone Rule-Based Analysis (no LLM needed)
# ============================================================


def run_standalone_analysis(image):
    """Run all quality checks without needing an LLM - pure rule-based."""
    if image is None:
        return "Please upload an image first.", None

    if isinstance(image, np.ndarray):
        image = Image.fromarray(image)

    # Initialize tools
    resolution_tool = ImageResolutionTool()
    face_tool = FaceDetectionTool()
    face_tool.setup()
    blur_tool = BlurDetectionTool()
    brightness_tool = BrightnessCheckTool()
    pose_tool = PoseEstimationTool()
    pose_tool.setup()
    occlusion_tool = OcclusionCheckTool()
    occlusion_tool.setup()

    # Run all checks
    results = {}
    results["resolution"] = resolution_tool.forward(image)
    results["face_detection"] = face_tool.forward(image)
    results["blur"] = blur_tool.forward(image)
    results["lighting"] = brightness_tool.forward(image)
    results["pose"] = pose_tool.forward(image)
    results["occlusion"] = occlusion_tool.forward(image)

    # Compile report
    report = "# 📸 Face Quality Assessment Report\n"
    report += "=" * 50 + "\n\n"

    check_icons = {
        "PASS": "✅",
        "REJECT": "❌",
        "NEEDS_IMPROVEMENT": "⚠️",
        "SKIP": "⏭️",
    }

    overall_pass = True
    has_warnings = False
    check_names = {
        "resolution": "📐 Image Resolution",
        "face_detection": "👤 Face Detection",
        "blur": "🔍 Sharpness/Blur",
        "lighting": "💡 Lighting",
        "pose": "🎯 Head Pose",
        "occlusion": "🕶️ Occlusion Check",
    }

    for key, result in results.items():
        status = "UNKNOWN"
        for line in result.split("\n"):
            if "Status:" in line:
                status = line.split("Status:")[1].strip()
                break

        icon = check_icons.get(status, "❓")
        report += f"## {icon} {check_names[key]}\n"
        report += f"{result}\n\n"
        report += "---\n\n"

        if status == "REJECT":
            overall_pass = False
        elif status == "NEEDS_IMPROVEMENT":
            has_warnings = True

    # Final verdict
    report += "# 🏁 FINAL VERDICT\n\n"
    if overall_pass and not has_warnings:
        verdict = "✅ **ACCEPTED** - Your photo meets all requirements for face recognition enrollment!"
        report += verdict + "\n\n"
        report += "Your photo will produce high-quality face embeddings for the attendance system.\n"
    elif overall_pass and has_warnings:
        verdict = "⚠️ **CONDITIONALLY ACCEPTED** - Photo is usable but could be better."
        report += verdict + "\n\n"
        report += "Your photo can be processed, but for best recognition accuracy, consider retaking with the suggested improvements.\n"
    else:
        verdict = "❌ **REJECTED** - Photo does not meet requirements. Please retake."
        report += verdict + "\n\n"
        report += (
            "Please address the issues marked with ❌ above and upload a new photo.\n"
        )

    report += "\n---\n"
    report += "*Smart Attendance System - Photo Quality Verification*\n"
    report += "*Powered by: OpenCV + Custom FIQA Pipeline*\n"

    return report, verdict


# ============================================================
# GRADIO UI
# ============================================================


def analyze_image(image, mode, api_key):
    """Main analysis function called by Gradio."""
    if image is None:
        return "❌ Please upload an image first."

    if isinstance(image, np.ndarray):
        pil_image = Image.fromarray(image)
    else:
        pil_image = image

    if mode == "🤖 AI Agent (requires API key)":
        if not api_key:
            return "⚠️ Please provide an API key for the AI Agent mode, or switch to Standalone mode."
        return run_agent_analysis(pil_image, api_key=api_key)
    else:
        report, _ = run_standalone_analysis(pil_image)
        return report


GUIDELINES = """
## 📋 Photo Requirements for Smart Attendance System

### ✅ Good Photo Checklist:
- **One person only** - Only your face in the frame
- **Face centered** - Your face should be in the center of the image
- **Good lighting** - Even, diffused light on your face (no harsh shadows)
- **Sharp/In focus** - Hold camera steady, ensure autofocus locks on your face
- **Frontal pose** - Look directly at the camera
- **No occlusions** - Remove sunglasses, masks, hats; push hair away from face
- **Minimum resolution** - At least 640x480 pixels (most phone cameras exceed this)
- **Face size** - Your face should occupy at least 20-40% of the image

### ❌ Common Rejection Reasons:
- Blurry or out-of-focus photos
- Face turned to the side (profile view)
- Wearing sunglasses or face mask
- Very dark or overexposed images
- Face too small (too far from camera)
- Multiple people in the photo
- Low resolution / heavily compressed image

### 🏫 About This System:
This is the enrollment photo verification for our **AI-powered Smart Attendance System** 
serving **15,000+ students**. Your enrollment photo is used to generate face embeddings 
(using AdaFace/ArcFace models) that enable automatic attendance marking through 
classroom cameras and mobile devices.

A high-quality enrollment photo = better recognition accuracy = fewer attendance errors!
"""


def build_ui():
    """Build the Gradio interface."""
    with gr.Blocks(
        title="Smart Attendance - Photo Quality Check",
        theme=gr.themes.Soft(),
    ) as demo:
        gr.Markdown(
            """
            # 🎓 Smart Attendance System - Photo Quality Verification
            ### Upload your enrollment photo to check if it meets face recognition requirements
            """
        )

        with gr.Row():
            with gr.Column(scale=1):
                image_input = gr.Image(
                    label="Upload Your Enrollment Photo",
                    type="numpy",
                    height=400,
                )
                with gr.Accordion("⚙️ Settings", open=False):
                    mode = gr.Radio(
                        choices=[
                            "📊 Standalone (No API key needed)",
                            "🤖 AI Agent (requires API key)",
                        ],
                        value="📊 Standalone (No API key needed)",
                        label="Analysis Mode",
                    )
                    api_key = gr.Textbox(
                        label="API Key (for AI Agent mode)",
                        placeholder="Enter HF token or OpenAI key...",
                        type="password",
                        visible=True,
                    )
                analyze_btn = gr.Button(
                    "🔍 Analyze Photo", variant="primary", size="lg"
                )

            with gr.Column(scale=1):
                output = gr.Markdown(
                    label="Analysis Results",
                    value="*Upload a photo and click 'Analyze Photo' to see results*",
                )

        with gr.Accordion("📋 Photo Guidelines & System Info", open=False):
            gr.Markdown(GUIDELINES)

        analyze_btn.click(
            fn=analyze_image,
            inputs=[image_input, mode, api_key],
            outputs=[output],
        )

    return demo


if __name__ == "__main__":
    # Get auth credentials from environment
    auth_user = os.environ.get("AGENT_UI_USER", "admin")
    auth_password = os.environ.get("AGENT_UI_PASSWORD")

    if not auth_password:
        logger.warning("No AGENT_UI_PASSWORD set - agent will be unprotected!")
        auth = None
    else:
        auth = (auth_user, auth_password)
        logger.info(
            f"Starting face quality agent with authentication for user: {auth_user}"
        )

    # Add health check endpoint
    import json
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/health":
                self.send_response(200)
                self.send_header("Content-type", "application/json")
                self.end_headers()
                health_data = {
                    "status": "healthy",
                    "service": "face-quality-agent",
                    "version": __version__,
                    "timestamp": time.time(),
                }
                self.wfile.write(json.dumps(health_data).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args):
            pass  # Suppress HTTP logs

    def start_health_server():
        server = HTTPServer(("0.0.0.0", 8862), HealthHandler)
        server.serve_forever()

    # Start health check server in background
    health_thread = threading.Thread(target=start_health_server, daemon=True)
    health_thread.start()
    logger.info("Health check endpoint available at http://0.0.0.0:8862/health")

    port = int(os.environ.get("PORT", "7860"))
    demo = build_ui()
    demo.launch(server_name="0.0.0.0", server_port=port, auth=auth)
