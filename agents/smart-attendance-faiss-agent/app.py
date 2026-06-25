"""
FAISS Index Management Agent - Main Application
=================================================
"""

import os
import sys
import time
from pathlib import Path

import gradio as gr

# Add project root to path for smartclass_common imports
sys.path.append(str(Path(__file__).parent.parent))
from smartclass_common.logging import setup_agent_logging

__version__ = "1.1.0"

# Initialize centralized logging
logger = setup_agent_logging("faiss-index-agent")

from backend_tools import (
    BackendStatusTool,
    ListStudentsTool,
    SyncFromBackendTool,
    SyncToBackendTool,
)
from tools import (
    BuildSectionIndexTool,
    CreateIndexTool,
    DiagnoseErrorTool,
    EncryptionStatusTool,
    EnrollStudentTool,
    EraseStudentTool,
    ErasureStatusTool,
    IndexInfoTool,
    IndexSearchTool,
    ListSectionIndicesTool,
    PublishIndexUpdateTool,
    RebuildIndexTool,
    ValidateIndexTool,
)

ALL_TOOLS = [
    IndexInfoTool(),
    ValidateIndexTool(),
    CreateIndexTool(),
    EnrollStudentTool(),
    EraseStudentTool(),
    ErasureStatusTool(),
    BuildSectionIndexTool(),
    ListSectionIndicesTool(),
    DiagnoseErrorTool(),
    IndexSearchTool(),
    PublishIndexUpdateTool(),
    RebuildIndexTool(),
    EncryptionStatusTool(),
    # Backend integration tools
    SyncFromBackendTool(),
    SyncToBackendTool(),
    BackendStatusTool(),
    ListStudentsTool(),
]

AGENT_INSTRUCTIONS = """You are the FAISS Index Management Agent for a Smart Attendance System 
serving 15,000 students. You specialize in vector similarity search for face recognition.

Responsibilities: Index CRUD, enrollment, section scoping, AES-256-GCM encryption, 
DPDP Act compliance (erasure), diagnostics, rebuilding, and backend integration.

Technical: IndexIDMap2(IndexFlatIP), 512-D AdaFace embeddings, ~15K students x 1-3 variants.
When handling errors: use diagnose_error. For status: use get_index_info + validate_index.
For erasure: confirm with check_erasure_status after erase_student.
For backend sync: use sync_from_backend/sync_to_backend and backend_status for health checks."""


def create_agent(api_key=None):
    from smolagents import InferenceClientModel, OpenAIServerModel, ToolCallingAgent

    if api_key and api_key.startswith("sk-"):
        model = OpenAIServerModel(model_id="gpt-4o", api_key=api_key)
    else:
        model = InferenceClientModel(
            model_id="Qwen/Qwen2.5-72B-Instruct",
            token=api_key or os.environ.get("HF_TOKEN"),
        )
    return ToolCallingAgent(
        tools=ALL_TOOLS, model=model, max_steps=15, instructions=AGENT_INSTRUCTIONS
    )


def run_standalone(command, **kwargs):
    tool_map = {t.name: t for t in ALL_TOOLS}
    cmd = command.strip().lower()
    ip = kwargs.get("index_path", "data/faiss_index.bin")

    result = "Commands: info, validate, create, erase, erasure_status, sections, encrypt, diagnose, rebuild, search"
    if cmd in ("info", "status"):
        result = tool_map["get_index_info"].forward(ip)
    elif cmd in ("validate", "check"):
        result = tool_map["validate_index"].forward(ip)
    elif cmd == "create":
        result = tool_map["create_index"].forward(
            ip, kwargs.get("dimension", 512), kwargs.get("encrypted", False)
        )
    elif cmd in ("erase", "remove"):
        result = tool_map["erase_student"].forward(ip, kwargs.get("student_id", ""))
    elif cmd == "erasure_status":
        result = tool_map["check_erasure_status"].forward(ip)
    elif cmd == "sections":
        result = tool_map["list_section_indices"].forward(
            kwargs.get("section_dir", "data/section_indices")
        )
    elif cmd in ("encrypt", "encryption"):
        result = tool_map["check_encryption"].forward(ip)
    elif cmd == "diagnose":
        result = tool_map["diagnose_error"].forward(kwargs.get("error_message", ""))
    elif cmd == "rebuild":
        result = tool_map["rebuild_index"].forward(kwargs.get("reason", "general"))
    elif cmd == "search":
        result = tool_map["search_index"].forward(ip)

    return result


def handle_agent_chat(message, history, api_key):
    if not api_key:
        return "Provide an API key (hf_... or sk-...) to use the agent."
    try:
        return str(create_agent(api_key).run(message))
    except Exception as e:
        return f"Agent error: {e}\n\nUse Standalone Tools tab instead."


def handle_standalone_action(
    action, index_path, student_id, error_msg, section_id, reason
):
    return run_standalone(
        action,
        index_path=index_path or "data/faiss_index.bin",
        student_id=student_id,
        error_message=error_msg,
        section_id=section_id,
        reason=reason,
    )


REFERENCE_DOC = """
## Index Architecture
```
Primary Index (data/faiss_index.bin) — 15K students x 512-D MobileFaceNet
Section Indices (data/section_indices/) — ~60 students each per classroom
```

## Student Map Schema (v1)
```json
{"schema_version": 1, "model": "adaface_ir_18.onnx", "embedding_dim": 512,
  "students": [{"id": "2024CS001", "name": "John Doe", "roll_number": "21B01A0501", "branch": "CSE", "section": "A"}]}
```

## DPDP Erasure: remove_student() -> blocklist + vector removal + log persistence
## Encryption: AES-256-GCM, serialize->encrypt->write (plaintext never on disk)
## Key Storage: /dev/shm/faiss.key (RAM disk) or FAISS_ENCRYPTION_KEY env var

| Error | Fix |
|-------|-----|
| FileNotFoundError | Build with scripts/build_student_faiss.py |
| embedding_dim mismatch | Rebuild with current model |
| index/map mismatch | Full rebuild from photos |
| InvalidTag (decrypt) | Check key, rebuild if lost |
"""


def build_ui():
    with gr.Blocks(
        title="FAISS Index Management Agent", theme=gr.themes.Soft()
    ) as demo:
        gr.Markdown(
            "# 🗃️ FAISS Index Management Agent\n### Smart Attendance - Vector Index & DPDP Compliance"
        )
        with gr.Tabs():
            with gr.Tab("🤖 Agent Chat"):
                gr.Markdown("Chat with the FAISS management agent (requires API key)")
                with gr.Row():
                    with gr.Column(scale=3):
                        chat_input = gr.Textbox(
                            label="Message",
                            placeholder="e.g., 'FAISS index failed with embedding_dim mismatch'",
                            lines=3,
                        )
                        chat_btn = gr.Button("Send", variant="primary")
                    with gr.Column(scale=1):
                        api_key = gr.Textbox(
                            label="API Key",
                            placeholder="hf_... or sk-...",
                            type="password",
                        )
                chat_output = gr.Markdown(label="Response")
                chat_btn.click(
                    handle_agent_chat,
                    [chat_input, gr.State([]), api_key],
                    [chat_output],
                )

            with gr.Tab("🔧 Standalone Tools"):
                gr.Markdown("Direct tool execution (no API key needed)")
                with gr.Row():
                    with gr.Column():
                        action = gr.Dropdown(
                            choices=[
                                "info",
                                "validate",
                                "create",
                                "erase",
                                "erasure_status",
                                "sections",
                                "encrypt",
                                "diagnose",
                                "rebuild",
                                "search",
                            ],
                            value="info",
                            label="Action",
                        )
                        index_path = gr.Textbox(
                            label="Index Path", value="data/faiss_index.bin"
                        )
                        student_id = gr.Textbox(
                            label="Student ID (erase)", placeholder="e.g., 2024CS001"
                        )
                        error_msg = gr.Textbox(
                            label="Error Message (diagnose)",
                            placeholder="Paste error...",
                        )
                        section_id = gr.Textbox(
                            label="Section ID", placeholder="e.g., AIML-3-A"
                        )
                        reason = gr.Dropdown(
                            choices=[
                                "general",
                                "model_upgrade",
                                "corruption",
                                "erasure_purge",
                                "bulk_enrollment",
                            ],
                            value="general",
                            label="Rebuild Reason",
                        )
                        run_btn = gr.Button("Execute", variant="primary")
                    with gr.Column():
                        tool_output = gr.Markdown(
                            value="*Select action and click Execute*"
                        )
                run_btn.click(
                    handle_standalone_action,
                    [action, index_path, student_id, error_msg, section_id, reason],
                    [tool_output],
                )

            with gr.Tab("📚 Reference"):
                gr.Markdown(REFERENCE_DOC)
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
        logger.info(f"Starting FAISS agent with authentication for user: {auth_user}")

    # Add health check endpoint
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/health":
                self.send_response(200)
                self.send_header("Content-type", "application/json")
                self.end_headers()
                health_data = {
                    "status": "healthy",
                    "service": "faiss-index-agent",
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
        server = HTTPServer(("0.0.0.0", 8860), HealthHandler)
        server.serve_forever()

    # Start health check server in background
    health_thread = threading.Thread(target=start_health_server, daemon=True)
    health_thread.start()
    logger.info("Health check endpoint available at http://0.0.0.0:8860/health")

    build_ui().launch(server_name="0.0.0.0", server_port=7860, auth=auth)
