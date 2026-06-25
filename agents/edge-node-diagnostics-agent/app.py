"""
Edge Node Diagnostics Agent - SmartClass Face Recognition Pipeline Troubleshooter

A conversational AI agent specialized in troubleshooting and optimizing
face recognition pipelines running on classroom edge devices (Raspberry Pi 5 / Intel NUC).

Architecture:
    tools.py              → EdgeNodeState, tool registry, tool selection, fault injection
    src/response_generator.py → Markdown diagnostic response generation
    app.py (this file)    → Gradio UI, chat orchestration, metrics polling
"""

import json
import os
import sys
import time
from collections.abc import Generator
from datetime import datetime
from pathlib import Path

import gradio as gr

# Add root to path for smartclass_common imports
sys.path.append(str(Path(__file__).parent.parent))
from smartclass_common.logging import setup_agent_logging

__version__ = "1.1.0"
logger = setup_agent_logging("edge_node_diagnostics_agent")

from src.response_generator import generate_response
from tools import (
    EdgeNodeState,
    build_tools_registry,
    determine_tools_to_call,
    inject_fault,
)

# ============================================================================
# SYSTEM PROMPT
# ============================================================================

SYSTEM_PROMPT = """You are the Edge Node Diagnostics Assistant for the SmartClass attendance system.

IMPORTANT: This is a RULE-BASED diagnostic assistant, not a full LLM agent. Tool selection 
is performed using keyword matching rules, not LLM reasoning. The system provides helpful 
diagnostic information but uses predefined logic to determine which tools to call.

You specialize in troubleshooting and optimizing the face recognition pipeline that runs on classroom edge devices (Raspberry Pi 5 or Intel NUC).

You understand the complete pipeline: video capture → face detection (SCRFD) → tracking (ByteTrack) → quality assessment → face alignment → embedding extraction (MobileFaceNet/AdaFace) → FAISS similarity search → identity evidence engine → event transmission (Redis Streams / HTTP fallback / SQLite queue).

When diagnosing issues:
1. The system automatically selects relevant diagnostic tools based on keywords in your query
2. Tool results are displayed to help identify the specific pipeline stage where problems occur
3. Responses include concrete configuration changes with exact YAML paths
4. Root causes are explained in technical but accessible terms
5. Both immediate fixes and long-term optimizations are suggested

Key configuration file: config/edge_config.yaml
Key metrics endpoint: http://localhost:9100/metrics (Prometheus format)

The diagnostic tools are automatically selected based on your query content."""

# ============================================================================
# GLOBAL STATE
# ============================================================================

edge_state = EdgeNodeState()
TOOLS = build_tools_registry(edge_state)

# ============================================================================
# AGENT LOGIC
# ============================================================================


def agent_respond(message: str, history: list) -> Generator:
    """Main agent response function with streaming and tool calls."""

    # Add user message
    history = [*history, {"role": "user", "content": message}]
    yield history

    # Determine which tools to call
    tools_needed = determine_tools_to_call(message)
    tool_results = {}

    # Execute tools and show them in chat
    for tool_name in tools_needed:
        tool = TOOLS[tool_name]
        result = tool["fn"]()
        tool_results[tool_name] = result

        # Display tool call in chat
        history = [
            *history,
            {
                "role": "assistant",
                "content": f"```json\n{json.dumps(result, indent=2, default=str)}\n```",
                "metadata": {"title": f"🔧 {tool_name}: {tool['description']}"},
            },
        ]
        yield history
        time.sleep(0.3)  # Simulate tool execution time

    # Generate response
    response = generate_response(message, tool_results)

    # Stream the response
    history = [*history, {"role": "assistant", "content": ""}]
    words = response.split(" ")
    for i in range(0, len(words), 3):
        chunk = " ".join(words[i : i + 3]) + " "
        history[-1]["content"] += chunk
        yield history
        time.sleep(0.02)


# ============================================================================
# METRICS POLLING FUNCTIONS
# ============================================================================


def poll_metrics():
    """Poll live metrics for the dashboard."""
    return edge_state.get_metrics()


def poll_status():
    """Poll pipeline status."""
    return edge_state.get_pipeline_status()


def reset_simulation():
    """Reset the simulated edge node state and rebuild tools registry."""
    global TOOLS
    edge_state.reset()
    TOOLS = build_tools_registry(edge_state)
    return "✅ Edge node simulation reset with new random state."


def handle_inject_fault(fault_type):
    """Wrapper for fault injection using global edge_state."""
    return inject_fault(edge_state, fault_type)


# ============================================================================
# GRADIO UI
# ============================================================================

CUSTOM_CSS = """
.tool-output {
    font-size: 0.85em;
    max-height: 200px;
    overflow-y: auto;
}
.metric-card {
    border: 1px solid #e0e0e0;
    border-radius: 8px;
    padding: 16px;
    margin: 8px;
}
"""

EXAMPLES = [
    "The edge node is only getting 2 FPS, how do I optimize?",
    "Faces are detected but never recognized",
    "I'm seeing duplicate attendance events for the same student",
    "The offline queue keeps growing, events aren't being sent",
    "Show me the current system status",
    "How do I tune the identity evidence engine?",
    "Tracking IDs keep switching between the same person",
    "What's the recommended configuration for a Raspberry Pi 5?",
    "Explain the quality gate and how to adjust it",
    "The CPU temperature is too high, what can I do?",
]

with gr.Blocks(title="Edge Node Diagnostics Agent") as demo:

    gr.Markdown(
        """
    # 🔬 Edge Node Diagnostics Agent
    ### SmartClass Face Recognition Pipeline Troubleshooter
    
    Specialized AI assistant for diagnosing and optimizing face recognition pipelines 
    running on classroom edge devices (Raspberry Pi 5 / Intel NUC).
    """
    )

    with gr.Sidebar():
        gr.Markdown("### 🎛️ Simulation Controls")
        gr.Markdown("*Inject faults to test diagnostics capabilities*")

        fault_dropdown = gr.Dropdown(
            choices=[
                "Low FPS",
                "Redis Disconnect",
                "No Recognitions",
                "High Temperature",
                "Tracking Chaos",
            ],
            label="Fault Type",
            value="Low FPS",
        )
        inject_btn = gr.Button("💥 Inject Fault", variant="secondary")
        reset_btn = gr.Button("🔄 Reset Node", variant="secondary")
        fault_status = gr.Textbox(label="Status", interactive=False, lines=2)

        inject_btn.click(handle_inject_fault, fault_dropdown, fault_status)
        reset_btn.click(reset_simulation, outputs=fault_status)

        gr.Markdown("---")
        gr.Markdown("### 📌 Quick Reference")
        gr.Markdown(
            """
        **Pipeline Flow:**
        1. 📷 Camera Capture
        2. 👤 Face Detection (SCRFD)
        3. 🎯 Face Tracking (ByteTrack)
        4. ✅ Quality Assessment
        5. 🔄 Face Alignment
        6. 🧠 Embedding (MobileFaceNet)
        7. 🔍 FAISS Search
        8. ⚖️ Evidence Engine
        9. 📡 Event Transmission
        """
        )

    with gr.Tabs():
        # ============ CHAT TAB ============
        with gr.Tab("💬 Diagnostics Chat", id="chat"):
            chatbot = gr.Chatbot(
                height=550,
                label="Edge Diagnostics Agent",
                placeholder="<center><h3>🔬 Edge Node Diagnostics Agent</h3><p>Ask me about pipeline performance, detection issues, recognition failures, tracking problems, or event delivery.</p></center>",
            )

            with gr.Row():
                msg = gr.Textbox(
                    placeholder="e.g., 'The edge node is only getting 2 FPS, how do I optimize?'",
                    show_label=False,
                    scale=8,
                    container=False,
                    autofocus=True,
                )
                submit_btn = gr.Button(
                    "Send", variant="primary", scale=1, min_width=100
                )
                clear_btn = gr.Button("Clear", scale=1, min_width=80)

            gr.Examples(
                examples=EXAMPLES,
                inputs=msg,
                label="💡 Try these questions:",
            )

            # Event handlers
            msg.submit(agent_respond, [msg, chatbot], chatbot).then(
                lambda: "", outputs=msg
            )

            submit_btn.click(agent_respond, [msg, chatbot], chatbot).then(
                lambda: "", outputs=msg
            )

            clear_btn.click(lambda: [], outputs=chatbot)

        # ============ METRICS TAB ============
        with gr.Tab("📊 Live Metrics", id="metrics"):
            gr.Markdown("### Real-time Edge Node Metrics")
            gr.Markdown("*Metrics update every 5 seconds (simulated)*")

            timer = gr.Timer(value=5, active=True)

            with gr.Row():
                metrics_json = gr.JSON(label="📈 Prometheus Metrics", scale=2)
                status_json = gr.JSON(label="🔋 Pipeline Status", scale=1)

            timer.tick(poll_metrics, outputs=metrics_json)
            timer.tick(poll_status, outputs=status_json)

        # ============ CONFIG TAB ============
        with gr.Tab("⚙️ Configuration", id="config"):
            gr.Markdown("### Edge Node Configuration")
            gr.Markdown("*Current `config/edge_config.yaml` settings*")

            with gr.Row():
                with gr.Column():
                    gr.Markdown("#### Detection Settings")
                    det_conf = gr.Slider(
                        0.1,
                        0.9,
                        value=0.5,
                        step=0.05,
                        label="Detection Confidence Threshold",
                    )
                    det_nms = gr.Slider(
                        0.1, 0.9, value=0.4, step=0.05, label="NMS Threshold"
                    )
                    det_skip = gr.Slider(
                        1, 10, value=3, step=1, label="Detect Every N Frames"
                    )

                    gr.Markdown("#### Recognition Settings")
                    rec_threshold = gr.Slider(
                        0.2, 0.8, value=0.45, step=0.05, label="FAISS Cosine Threshold"
                    )
                    rec_skip = gr.Slider(
                        1, 15, value=5, step=1, label="Recognize Every N Frames"
                    )

                with gr.Column():
                    gr.Markdown("#### Tracking Settings")
                    track_thresh = gr.Slider(
                        0.1, 0.9, value=0.5, step=0.05, label="Track Birth Threshold"
                    )
                    track_buffer = gr.Slider(
                        10, 120, value=30, step=5, label="Track Buffer (frames)"
                    )
                    match_thresh = gr.Slider(
                        0.3, 1.0, value=0.8, step=0.05, label="Match Threshold"
                    )

                    gr.Markdown("#### Identity Engine")
                    min_evidence = gr.Slider(
                        1, 10, value=3, step=1, label="Min Evidence Count"
                    )
                    consensus = gr.Slider(
                        0.5, 1.0, value=0.75, step=0.05, label="Consensus Threshold"
                    )
                    cooldown = gr.Slider(
                        30, 600, value=300, step=30, label="Cooldown (seconds)"
                    )

            with gr.Row():
                save_btn = gr.Button("💾 Apply Configuration", variant="primary")
                config_status = gr.Textbox(label="Status", interactive=False)

            def apply_config(
                det_c, det_n, det_s, rec_t, rec_s, tr_t, tr_b, m_t, me, cs, cd
            ):
                edge_state.config["models"]["detector"]["conf_threshold"] = det_c
                edge_state.config["models"]["detector"]["nms_threshold"] = det_n
                edge_state.config["pipeline"]["detect_every_n_frames"] = det_s
                edge_state.config["faiss"]["cosine_threshold"] = rec_t
                edge_state.config["pipeline"]["recognize_every_n_frames"] = rec_s
                edge_state.config["tracker"]["track_thresh"] = tr_t
                edge_state.config["tracker"]["track_buffer"] = tr_b
                edge_state.config["tracker"]["match_thresh"] = m_t
                edge_state.config["identity"]["min_evidence_count"] = me
                edge_state.config["identity"]["consensus_threshold"] = cs
                edge_state.config["identity"]["cooldown_seconds"] = cd
                return (
                    f"✅ Configuration applied at {datetime.now().strftime('%H:%M:%S')}"
                )

            save_btn.click(
                apply_config,
                [
                    det_conf,
                    det_nms,
                    det_skip,
                    rec_threshold,
                    rec_skip,
                    track_thresh,
                    track_buffer,
                    match_thresh,
                    min_evidence,
                    consensus,
                    cooldown,
                ],
                config_status,
            )

        # ============ ARCHITECTURE TAB ============
        with gr.Tab("📐 Architecture", id="arch"):
            gr.Markdown(
                """
### SmartClass Edge Node Pipeline Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        EDGE NODE (Pi 5 / NUC)                        │
├─────────────────────────────────────────────────────────────────────┤
│                                                                       │
│  ┌──────────┐    ┌───────────┐    ┌──────────┐    ┌──────────────┐  │
│  │  Camera   │───▶│  Detector │───▶│  Tracker │───▶│  Quality     │  │
│  │  Capture  │    │  (SCRFD)  │    │(ByteTrack)│    │  Assessment  │  │
│  └──────────┘    └───────────┘    └──────────┘    └──────────────┘  │
│                                                           │           │
│                                                           ▼           │
│  ┌──────────────┐    ┌───────────┐    ┌──────────┐    ┌─────────┐  │
│  │   Identity   │◀───│   FAISS   │◀───│ Embedding│◀───│  Face   │  │
│  │   Evidence   │    │  Search   │    │(MobileFN)│    │  Align  │  │
│  │   Engine     │    └───────────┘    └──────────┘    └─────────┘  │
│  └──────────────┘                                                    │
│         │                                                             │
│         ▼                                                             │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    Event Transmission                          │   │
│  │  ┌─────────┐   ┌──────────────┐   ┌─────────────────────┐   │   │
│  │  │  Redis  │──▶│ HTTP Fallback│──▶│  SQLite Offline Q   │   │   │
│  │  │ Streams │   │   (REST API) │   │  (retry background) │   │   │
│  │  └─────────┘   └──────────────┘   └─────────────────────┘   │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                                                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │  Prometheus Metrics (port 9100)                                │   │
│  │  FPS | Latency | Tracks | Temp | Memory | Queue | Events     │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                                                                       │
└─────────────────────────────────────────────────────────────────────┘
```

### Key Source Files

| File | Purpose |
|------|---------|
| `src/main_pipeline.py` | CameraPipeline orchestration |
| `src/capture.py` | Camera frame capture (USB/RTSP) |
| `src/detector.py` | SCRFD face detection |
| `src/tracker.py` | ByteTrack face tracking |
| `src/face_quality.py` | FIQA quality scoring |
| `src/face_align.py` | Face alignment & warping |
| `src/face_enhance.py` | MSRCR Retinex / CLAHE |
| `src/recognizer.py` | MobileFaceNet embedding |
| `src/ensemble_recognizer.py` | AdaFace + MFN dual model |
| `src/identity_evidence_engine.py` | Global identity fusion |
| `src/event_sender.py` | Event transmission logic |
| `src/edge_metrics.py` | Prometheus metrics export |

### Configuration

All settings in `config/edge_config.yaml`. Key sections:
- `pipeline` — Frame processing rates, idle mode
- `models` — Model paths, thresholds, execution providers
- `faiss` — Index path, similarity threshold, GPU mode
- `tracker` — ByteTrack parameters
- `identity` — Evidence engine tuning
- `cameras` — Camera sources
- `redis` / `http_fallback` / `offline_queue` — Event delivery
- `quality_gate` — Face crop quality requirements
            """
            )

        # ============ HELP TAB ============
        with gr.Tab("❓ Help", id="help"):
            gr.Markdown(
                """
### How to Use This Agent

**1. Ask Natural Language Questions**
Simply describe your problem in the chat. The agent will:
- Automatically query relevant diagnostic tools
- Show raw data from the edge node (collapsible)
- Provide analysis and recommendations

**2. Common Troubleshooting Scenarios**

| Problem | What to Ask |
|---------|-------------|
| Low FPS | "Pipeline is slow, only getting X FPS" |
| No recognitions | "Faces are detected but never recognized" |
| Duplicate events | "Same student marked present twice" |
| Events not sending | "Offline queue keeps growing" |
| Tracking issues | "Track IDs keep switching" |
| False detections | "Detecting faces where there are none" |
| Model errors | "Detection model won't load" |
| Overheating | "CPU temperature is too high" |

**3. Simulation Controls (Sidebar)**
Use the sidebar to inject faults and test the agent's diagnostic capabilities:
- **Low FPS** — Simulates heavy processing load
- **Redis Disconnect** — Simulates network failure
- **No Recognitions** — Simulates overly strict thresholds
- **High Temperature** — Simulates thermal throttling
- **Tracking Chaos** — Simulates too many ghost tracks

**4. Configuration Tab**
Adjust edge node parameters in real-time and see how they affect the system.

**5. Metrics Tab**
View live (simulated) Prometheus metrics from the edge node.

---

### Technical Reference

**Prometheus Metrics (port 9100):**
```
smartclass_edge_fps                    # Overall frames per second
smartclass_detection_latency_ms        # Time per detection
smartclass_recognition_latency_ms      # Time per recognition
smartclass_tracking_active_tracks      # Active face tracks
smartclass_cpu_temp_celsius            # CPU temperature
smartclass_memory_usage_percent        # RAM usage
smartclass_offline_queue_depth         # Queued events
smartclass_events_sent_total           # Successfully sent events
smartclass_events_failed_total         # Failed event deliveries
smartclass_faces_detected_total        # Total detections
smartclass_faces_recognized_total      # Successful recognitions
smartclass_recognition_confidence_avg  # Average match confidence
```

**Key Config Paths:**
- `config/edge_config.yaml` → All settings
- `models/scrfd_2.5g.onnx` → Detection model
- `models/mobilefacenet_v2.onnx` → Recognition model
- `data/student_index.faiss` → FAISS vector index
- `data/student_map.json` → ID → student name mapping
- `data/offline_queue.db` → SQLite fallback queue
            """
            )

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
            f"Starting edge diagnostics agent with authentication for user: {auth_user}"
        )

    demo.launch(theme=gr.themes.Soft(), css=CUSTOM_CSS, auth=auth)
