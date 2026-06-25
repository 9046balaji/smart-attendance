"""
Student Enrollment Agent - Main Application
============================================
A Gradio-based AI agent for managing student enrollment in the SmartClass
Attendance System. Handles CSV import, photo processing, face alignment,
embedding extraction, and FAISS index updates.

Architecture:
- Gradio UI for student-facing enrollment
- smolagents ToolCallingAgent for AI-powered guidance (optional)
- Rule-based pipeline for offline/standalone operation

Usage:
    python app.py                          # Standalone mode (no LLM needed)
    HF_TOKEN=xxx python app.py             # AI Agent mode with HuggingFace
    OPENAI_API_KEY=xxx python app.py       # AI Agent mode with OpenAI
"""

import json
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
logger = setup_agent_logging("student-enrollment-agent")

from tools import (
    AlignFaceTool,
    AssessPhotoQualityTool,
    BatchEnrollStudentsTool,
    DetectEnrollmentFaceTool,
    ExtractEmbeddingTool,
    GenerateAugmentationsTool,
    GetEnrollmentStatusTool,
    ImportCSVTool,
    UpdateFAISSIndexTool,
    UploadPhotoTool,
    ValidateCSVFormatTool,
    VerifyEnrollmentTool,
)

# ============================================================
# Tool Instances (Rule-Based Mode)
# ============================================================


def get_tools():
    """Initialize and return all tool instances."""
    return {
        "import_csv": ImportCSVTool(),
        "validate_csv": ValidateCSVFormatTool(),
        "upload_photo": UploadPhotoTool(),
        "detect_face": DetectEnrollmentFaceTool(),
        "assess_quality": AssessPhotoQualityTool(),
        "align_face": AlignFaceTool(),
        "extract_embedding": ExtractEmbeddingTool(),
        "generate_augmentations": GenerateAugmentationsTool(),
        "update_faiss": UpdateFAISSIndexTool(),
        "verify_enrollment": VerifyEnrollmentTool(),
        "batch_enroll": BatchEnrollStudentsTool(),
        "get_status": GetEnrollmentStatusTool(),
    }


# ============================================================
# smolagents-based Agent (Optional - requires LLM API key)
# ============================================================


def create_agent(api_key: str | None = None, model_provider: str = "huggingface"):
    """Create the enrollment agent using smolagents with a vision LLM backbone."""
    from smolagents import InferenceClientModel, OpenAIServerModel, ToolCallingAgent

    tools = [
        ImportCSVTool(),
        ValidateCSVFormatTool(),
        UploadPhotoTool(),
        DetectEnrollmentFaceTool(),
        AssessPhotoQualityTool(),
        AlignFaceTool(),
        ExtractEmbeddingTool(),
        GenerateAugmentationsTool(),
        UpdateFAISSIndexTool(),
        VerifyEnrollmentTool(),
        BatchEnrollStudentsTool(),
        GetEnrollmentStatusTool(),
    ]

    if model_provider == "openai" and api_key:
        model = OpenAIServerModel(model_id="gpt-4o", api_key=api_key)
    else:
        model = InferenceClientModel(
            model_id="Qwen/Qwen2.5-72B-Instruct",
            token=api_key or os.environ.get("HF_TOKEN"),
        )

    agent = ToolCallingAgent(
        tools=tools,
        model=model,
        max_steps=15,
        instructions="""You are the Student Enrollment Agent for the SmartClass Attendance System.

Your job is to help administrators enroll students into the face recognition attendance system.

## Enrollment Workflow

1. **CSV Import**: Import student records from CSV files in `data/collage data/`
   - Use `import_csv` to validate and preview
   - Use `validate_csv_format` to check format

2. **Photo Upload**: Process student enrollment photos
   - Use `upload_photo` to handle photo uploads
   - Photos must be JPEG/PNG, min 320x240 pixels

3. **Face Detection**: Detect and validate faces
   - Use `detect_enrollment_face` to find faces
   - Must have exactly one face per photo

4. **Quality Assessment**: Check photo quality
   - Use `assess_photo_quality` to verify quality
   - Checks: blur, lighting, resolution

5. **Face Alignment**: Align to canonical pose
   - Use `align_face` to create 112x112 aligned face
   - Corrects rotation and scale

6. **Embedding Extraction**: Generate face embedding
   - Use `extract_embedding` with MobileFaceNet
   - Creates 512-dimensional vector

7. **FAISS Update**: Add to search index
   - Use `update_faiss_index` to add embedding
   - Updates both index and student map

8. **Verification**: Confirm enrollment works
   - Use `verify_enrollment` to test recognition
   - Should return same student as top match

## Batch Processing

For bulk enrollment, use `batch_enroll_students` with a JSON array:
```json
[
  {"student_id": "2024CS001", "name": "John Doe", "section": "AIML-3-A", "photo_path": "photos/001.jpg"},
  ...
]
```

## Status Checking

Use `get_enrollment_status` to check:
- Total students enrolled
- Students by section/branch
- Index health

## Important Notes

- Always verify enrollment after adding
- Check for duplicate Student_IDs before adding
- Photos should be front-facing, good lighting
- Minimum face size is 80x80 pixels

Be helpful and provide clear, actionable feedback to the user.
Format responses with clear sections and next steps.""",
    )
    return agent


def run_agent_task(
    task: str, api_key: str | None = None, model_provider: str = "huggingface"
):
    """Run a task through the AI agent."""
    try:
        agent = create_agent(api_key=api_key, model_provider=model_provider)
        result = agent.run(task)
        return result
    except Exception as e:
        return f"Agent error: {e!s}\n\nTry using the standalone tools instead."


# ============================================================
# Standalone Functions (No LLM Required)
# ============================================================


def standalone_import_csv(file_path: str, dry_run: bool) -> str:
    """Import CSV in standalone mode."""
    tool = ImportCSVTool()
    return tool.forward(file_path, dry_run)


def standalone_validate_csv(file_path: str) -> str:
    """Validate CSV in standalone mode."""
    tool = ValidateCSVFormatTool()
    return tool.forward(file_path)


def standalone_upload_photo(student_id: str, photo, photo_type: str) -> str:
    """Upload photo in standalone mode."""
    if photo is None:
        return "Please upload a photo first."

    tool = UploadPhotoTool()

    # Save uploaded image temporarily
    if isinstance(photo, np.ndarray):
        img = Image.fromarray(photo)
    else:
        img = photo

    temp_path = f"/tmp/enroll_{student_id}.jpg"
    img.save(temp_path, quality=95)

    return tool.forward(student_id, temp_path, photo_type)


def standalone_detect_face(photo_path: str, min_size: int) -> str:
    """Detect face in standalone mode."""
    tool = DetectEnrollmentFaceTool()
    tool.setup()
    return tool.forward(photo_path, min_size)


def standalone_assess_quality(photo_path: str, min_blur: float) -> str:
    """Assess quality in standalone mode."""
    tool = AssessPhotoQualityTool()
    return tool.forward(photo_path, min_blur)


def standalone_align_face(photo_path: str, output_size: int) -> str:
    """Align face in standalone mode."""
    tool = AlignFaceTool()
    tool.setup()
    return tool.forward(photo_path, output_size)


def standalone_extract_embedding(aligned_path: str, model_path: str) -> str:
    """Extract embedding in standalone mode."""
    tool = ExtractEmbeddingTool()
    tool.setup(model_path)
    return tool.forward(aligned_path, model_path)


def standalone_update_faiss(
    student_id: str, embedding_path: str, name: str, section: str
) -> str:
    """Update FAISS in standalone mode."""
    tool = UpdateFAISSIndexTool()
    return tool.forward(student_id, embedding_path, name, section)


def standalone_verify(student_id: str, embedding_path: str) -> str:
    """Verify enrollment in standalone mode."""
    tool = VerifyEnrollmentTool()
    return tool.forward(student_id, embedding_path=embedding_path)


def standalone_get_status(section: str) -> str:
    """Get status in standalone mode."""
    tool = GetEnrollmentStatusTool()
    return tool.forward(section=section)


def standalone_batch_enroll(
    students_json: str, skip_quality: bool, generate_variants: bool
) -> str:
    """Batch enroll in standalone mode."""
    tool = BatchEnrollStudentsTool()
    return tool.forward(students_json, skip_quality, generate_variants)


# ============================================================
# Photo Analysis Pipeline (Combined)
# ============================================================


def analyze_enrollment_photo(image, student_id: str, student_name: str, section: str):
    """Run full analysis on an enrollment photo."""
    if image is None:
        return "Please upload a photo first.", ""

    if not student_id:
        return "Student ID is required.", ""

    results = []
    temp_files = []
    verify_result = ""

    try:
        # Save image temporarily
        if isinstance(image, np.ndarray):
            img = Image.fromarray(image)
        else:
            img = image

        temp_photo = f"/tmp/enroll_{student_id}.jpg"
        img.save(temp_photo, quality=95)
        temp_files.append(temp_photo)

        for _ in [1]:
            results.append("## Step 1: Upload Photo")
            upload_tool = UploadPhotoTool()
            upload_result = upload_tool.forward(student_id, temp_photo, "portrait")
            results.append(upload_result)

            if "[FAIL]" in upload_result:
                break

            # Step 2: Detect face
            results.append("\n## Step 2: Detect Face")
            detect_tool = DetectEnrollmentFaceTool()
            detect_tool.setup()
            detect_result = detect_tool.forward(temp_photo, 80, True)
            results.append(detect_result)

            if "[FAIL]" in detect_result:
                break

            # Find crop
            crop_path = f"data/face_crops/enroll_{student_id}_face.jpg"
            if not os.path.exists(crop_path):
                crop_path = temp_photo

            # Step 3: Quality assessment
            results.append("\n## Step 3: Quality Assessment")
            quality_tool = AssessPhotoQualityTool()
            quality_result = quality_tool.forward(crop_path)
            results.append(quality_result)

            if "[FAIL]" in quality_result:
                break

            # Step 4: Align face
            results.append("\n## Step 4: Align Face")
            align_tool = AlignFaceTool()
            align_tool.setup()
            align_result = align_tool.forward(crop_path, 112)
            results.append(align_result)

            if "[FAIL]" in align_result:
                break

            # Find aligned face
            aligned_path = f"data/aligned_faces/enroll_{student_id}_face_aligned.jpg"
            if not os.path.exists(aligned_path):
                break

            # Step 5: Extract embedding
            results.append("\n## Step 5: Extract Embedding")
            embed_tool = ExtractEmbeddingTool()
            embed_result = embed_tool.forward(aligned_path)
            results.append(embed_result)

            if "[FAIL]" in embed_result:
                break

            # Find embedding
            embedding_path = f"data/embeddings/enroll_{student_id}_face_aligned.npy"
            if not os.path.exists(embedding_path):
                break

            # Step 6: Update FAISS
            results.append("\n## Step 6: Update FAISS Index")
            faiss_tool = UpdateFAISSIndexTool()
            faiss_result = faiss_tool.forward(
                student_id, embedding_path, student_name, section
            )
            results.append(faiss_result)

            # Step 7: Verify
            results.append("\n## Step 7: Verify Enrollment")
            verify_tool = VerifyEnrollmentTool()
            verify_result = verify_tool.forward(
                student_id, embedding_path=embedding_path
            )
            results.append(verify_result)

        # Summary
        if "[SUCCESS]" in verify_result:
            summary = f"""
## Enrollment Complete

**Student**: {student_name or student_id}
**ID**: {student_id}
**Section**: {section or 'Not specified'}

The student has been successfully enrolled and verified.
"""
        else:
            summary = "\n## Enrollment Issues Detected\nPlease review the steps above."

        return "\n\n".join(results), summary

    except Exception as e:
        return "\n\n".join(results) + f"\n\nError: {e!s}", ""


# ============================================================
# GRADIO UI
# ============================================================

GUIDELINES = """
## Student Enrollment Guidelines

### Photo Requirements
- **Format**: JPEG or PNG
- **Resolution**: Minimum 320x240 pixels
- **Face Size**: Minimum 80x80 pixels
- **Position**: Front-facing, centered
- **Lighting**: Even, no harsh shadows
- **Expression**: Neutral, mouth closed

### Enrollment Process
1. Upload student photo
2. System detects face
3. Quality assessment runs
4. Face is aligned to 112x112
5. Embedding is extracted (512-dim)
6. Added to FAISS search index
7. Enrollment is verified

### CSV Bulk Import
Upload CSV files with columns:
- `Student_ID` (required)
- `Name` (required)
- `Branch` (required)
- `Section` (required)
- `Roll_Number`, `Email`, `Phone` (optional)
"""


def build_ui():
    """Build the Gradio interface."""
    with gr.Blocks(
        title="SmartClass - Student Enrollment",
        theme=gr.themes.Soft(),
    ) as demo:
        gr.Markdown(
            """
            # Student Enrollment Agent
            ### SmartClass Attendance System
            """
        )

        with gr.Tabs():
            # Tab 1: Single Student Enrollment
            with gr.TabItem("Single Enrollment"):
                with gr.Row():
                    with gr.Column(scale=1):
                        gr.Markdown("### Student Information")
                        student_id = gr.Textbox(
                            label="Student ID", placeholder="e.g., 2024CS001"
                        )
                        student_name = gr.Textbox(
                            label="Student Name", placeholder="e.g., John Doe"
                        )
                        section = gr.Textbox(
                            label="Section", placeholder="e.g., AIML-3-A"
                        )

                        gr.Markdown("### Photo Upload")
                        photo_input = gr.Image(
                            label="Enrollment Photo", type="numpy", height=300
                        )

                        enroll_btn = gr.Button(
                            "Process Enrollment", variant="primary", size="lg"
                        )

                    with gr.Column(scale=2):
                        output = gr.Markdown(label="Processing Results")
                        summary = gr.Markdown(label="Summary")

                enroll_btn.click(
                    fn=analyze_enrollment_photo,
                    inputs=[photo_input, student_id, student_name, section],
                    outputs=[output, summary],
                )

            # Tab 2: Bulk CSV Import
            with gr.TabItem("CSV Import"):
                with gr.Row():
                    with gr.Column(scale=1):
                        csv_file = gr.Textbox(
                            label="CSV File Path",
                            placeholder="data/collage data/B. Tech.. Details - 2024-28.csv",
                            lines=1,
                        )
                        dry_run = gr.Checkbox(
                            label="Dry Run (validate only)", value=True
                        )

                        with gr.Row():
                            validate_btn = gr.Button("Validate CSV")
                            import_btn = gr.Button("Import CSV", variant="primary")

                        csv_output = gr.Markdown(label="Results")

                    with gr.Column(scale=1):
                        gr.Markdown("### Batch Enrollment JSON")
                        batch_json = gr.Code(
                            label="Students JSON",
                            language="json",
                            lines=10,
                            value='[\n  {"student_id": "2024CS001", "name": "John Doe", "section": "AIML-3-A", "photo_path": "photos/001.jpg"}\n]',
                        )
                        skip_quality = gr.Checkbox(
                            label="Skip Quality Check", value=False
                        )
                        gen_variants = gr.Checkbox(
                            label="Generate Variants", value=False
                        )
                        batch_btn = gr.Button("Process Batch", variant="primary")
                        batch_output = gr.Markdown(label="Batch Results")

                validate_btn.click(
                    fn=standalone_validate_csv,
                    inputs=[csv_file],
                    outputs=[csv_output],
                )

                import_btn.click(
                    fn=standalone_import_csv,
                    inputs=[csv_file, dry_run],
                    outputs=[csv_output],
                )

                batch_btn.click(
                    fn=standalone_batch_enroll,
                    inputs=[batch_json, skip_quality, gen_variants],
                    outputs=[batch_output],
                )

            # Tab 3: Individual Tools
            with gr.TabItem("Tools"):
                gr.Markdown("### Individual Tool Access")

                with gr.Accordion("Face Detection & Quality", open=True):
                    with gr.Row():
                        detect_path = gr.Textbox(
                            label="Photo Path", placeholder="/path/to/photo.jpg"
                        )
                        detect_min_size = gr.Number(label="Min Face Size", value=80)
                        detect_btn = gr.Button("Detect Face")
                        detect_output = gr.Markdown()

                    with gr.Row():
                        quality_path = gr.Textbox(
                            label="Photo Path", placeholder="/path/to/photo.jpg"
                        )
                        quality_min_blur = gr.Number(label="Min Blur Score", value=100)
                        quality_btn = gr.Button("Assess Quality")
                        quality_output = gr.Markdown()

                    detect_btn.click(
                        fn=standalone_detect_face,
                        inputs=[detect_path, detect_min_size],
                        outputs=[detect_output],
                    )

                    quality_btn.click(
                        fn=standalone_assess_quality,
                        inputs=[quality_path, quality_min_blur],
                        outputs=[quality_output],
                    )

                with gr.Accordion("Face Alignment & Embedding", open=True):
                    with gr.Row():
                        align_path = gr.Textbox(
                            label="Photo Path", placeholder="/path/to/photo.jpg"
                        )
                        align_size = gr.Number(label="Output Size", value=112)
                        align_btn = gr.Button("Align Face")
                        align_output = gr.Markdown()

                    with gr.Row():
                        embed_path = gr.Textbox(
                            label="Aligned Face Path",
                            placeholder="/path/to/aligned.jpg",
                        )
                        embed_model = gr.Textbox(
                            label="Model Path", value="models/w600k_mbf.onnx"
                        )
                        embed_btn = gr.Button("Extract Embedding")
                        embed_output = gr.Markdown()

                    align_btn.click(
                        fn=standalone_align_face,
                        inputs=[align_path, align_size],
                        outputs=[align_output],
                    )

                    embed_btn.click(
                        fn=standalone_extract_embedding,
                        inputs=[embed_path, embed_model],
                        outputs=[embed_output],
                    )

                with gr.Accordion("FAISS Index", open=True):
                    with gr.Row():
                        faiss_student_id = gr.Textbox(label="Student ID")
                        faiss_embed_path = gr.Textbox(label="Embedding Path")
                        faiss_name = gr.Textbox(label="Student Name")
                        faiss_section = gr.Textbox(label="Section")
                        faiss_btn = gr.Button("Update FAISS")
                        faiss_output = gr.Markdown()

                    with gr.Row():
                        verify_id = gr.Textbox(label="Student ID")
                        verify_embed = gr.Textbox(label="Embedding Path (optional)")
                        verify_btn = gr.Button("Verify Enrollment")
                        verify_output = gr.Markdown()

                    faiss_btn.click(
                        fn=standalone_update_faiss,
                        inputs=[
                            faiss_student_id,
                            faiss_embed_path,
                            faiss_name,
                            faiss_section,
                        ],
                        outputs=[faiss_output],
                    )

                    verify_btn.click(
                        fn=standalone_verify,
                        inputs=[verify_id, verify_embed],
                        outputs=[verify_output],
                    )

            # Tab 4: Status
            with gr.TabItem("Status"):
                with gr.Row():
                    status_section = gr.Textbox(
                        label="Filter by Section (optional)", placeholder="AIML-3-A"
                    )
                    status_btn = gr.Button("Get Status", variant="primary")
                    status_output = gr.Markdown()

                status_btn.click(
                    fn=standalone_get_status,
                    inputs=[status_section],
                    outputs=[status_output],
                )

            # Tab 5: Guidelines
            with gr.TabItem("Guidelines"):
                gr.Markdown(GUIDELINES)

        # Footer
        gr.Markdown(
            """
            ---
            **SmartClass Attendance System** | Student Enrollment Agent v1.0
            """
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
            f"Starting enrollment agent with authentication for user: {auth_user}"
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
                    "service": "student-enrollment-agent",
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
        server = HTTPServer(("0.0.0.0", 8861), HealthHandler)
        server.serve_forever()

    # Start health check server in background
    health_thread = threading.Thread(target=start_health_server, daemon=True)
    health_thread.start()
    logger.info("Health check endpoint available at http://0.0.0.0:8861/health")

    # Create necessary directories
    os.makedirs("data/enrollment_photos", exist_ok=True)
    os.makedirs("data/face_crops", exist_ok=True)
    os.makedirs("data/aligned_faces", exist_ok=True)
    os.makedirs("data/embeddings", exist_ok=True)
    os.makedirs("data/augmented", exist_ok=True)

    port = int(os.environ.get("PORT", "7861"))
    demo = build_ui()
    demo.launch(server_name="0.0.0.0", server_port=port, auth=auth)
