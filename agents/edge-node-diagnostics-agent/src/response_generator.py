"""
Edge Node Diagnostics Agent - Response Generator

Generates diagnostic markdown responses for the agent's chat interface
based on tool results and user queries.
"""


def generate_response(message: str, tool_results: dict) -> str:
    """Generate a diagnostic response based on user query and tool results."""
    message_lower = message.lower()

    # FPS optimization
    if any(
        w in message_lower for w in ["fps", "slow", "performance", "speed", "optimize"]
    ):
        generator = _generate_fps_response
    # Faces detected but not recognized
    elif any(
        phrase in message_lower
        for phrase in ["not recognized", "never recognized", "detected but"]
    ):
        generator = _generate_recognition_failure_response
    # Tracking issues
    elif any(
        w in message_lower
        for w in ["track", "id switch", "duplicate", "same person different"]
    ):
        generator = _generate_tracking_response
    # Event transmission
    elif any(
        w in message_lower
        for w in ["event", "redis", "queue", "transmit", "offline", "delivery"]
    ):
        generator = _generate_event_response
    # Error log analysis
    elif any(w in message_lower for w in ["error", "fail", "crash", "log", "warn"]):
        generator = _generate_error_response
    # Configuration query
    elif any(w in message_lower for w in ["config", "setting", "parameter", "yaml"]):
        generator = _generate_config_response
    # Identity engine
    elif any(
        w in message_lower
        for w in ["evidence", "consensus", "identity engine", "fusion"]
    ):
        generator = _generate_identity_response
    # General status/overview (default)
    else:
        generator = _generate_overview_response

    return generator(tool_results)


# ============================================================================
# PRIVATE RESPONSE GENERATORS
# ============================================================================


def _generate_fps_response(tool_results: dict) -> str:
    metrics = tool_results.get("get_metrics", {})
    fps = metrics.get("smartclass_edge_fps", 0)
    det_lat = metrics.get("smartclass_detection_latency_ms", 0)
    rec_lat = metrics.get("smartclass_recognition_latency_ms", 0)

    response = f"""## 📊 Pipeline Performance Analysis

**Current FPS:** {fps}
**Detection Latency:** {det_lat}ms
**Recognition Latency:** {rec_lat}ms

### Bottleneck Analysis

"""
    if fps < 10:
        response += f"""⚠️ **Critical: FPS is dangerously low.** The pipeline cannot keep up with the camera frame rate.

### Root Cause Analysis
The most common causes of low FPS on edge devices:

1. **Recognition is the bottleneck** ({det_lat}ms per call) — it runs on every Nth frame
2. **Detection is too frequent** — check `pipeline.detect_every_n_frames`
3. **Too many active tracks** consuming resources
4. **Thermal throttling** — check CPU temperature

### Recommended Actions

#### Immediate Fixes:
```yaml
# config/edge_config.yaml
pipeline:
  detect_every_n_frames: 5    # Increase from current 3
  recognize_every_n_frames: 8  # Increase from current 5
  idle_mode:
    enabled: true
    timeout_seconds: 15        # Enter idle faster
    fps_target: 3
```

#### If still slow:
- Switch to SCRFD-0.5G model (smaller, faster): `models.detector.path: models/scrfd_0.5g.onnx`
- Enable execution provider optimization: Set `models.detector.execution_provider: TensorrtExecutionProvider` if TensorRT is available
- Reduce detection input size: `models.detector.input_size: [320, 320]` (trade detection range for speed)
"""
    elif fps < 20:
        response += """⚡ **Warning: FPS is below optimal.** Target is 24+ FPS for smooth tracking.

### Recommendations:
1. **Increase frame skip ratios:**
   - `pipeline.detect_every_n_frames`: 4 (from 3)
   - `pipeline.recognize_every_n_frames`: 6 (from 5)

2. **Enable idle mode** to conserve resources when no faces present:
   ```yaml
   pipeline.idle_mode.enabled: true
   pipeline.idle_mode.timeout_seconds: 20
   ```

3. **Quality gate is likely too lenient** — accepting too many low-quality crops increases recognition load:
   ```yaml
   quality_gate.min_quality_score: 0.4  # Raise from 0.3
   quality_gate.min_face_size: 100      # Raise from 80
   ```
"""
    else:
        response += f"""✅ **FPS is healthy ({fps}).** Pipeline is performing within expected parameters.

Current performance breakdown:
- Detection: {det_lat}ms (target: <30ms) {'✅' if det_lat < 30 else '⚠️'}
- Recognition: {rec_lat}ms (target: <50ms) {'✅' if rec_lat < 50 else '⚠️'}

No immediate optimization needed, but you can further improve by:
- Enabling GPU acceleration if hardware supports it
- Using the ensemble recognizer only for edge cases
"""
    return response


def _generate_recognition_failure_response(tool_results: dict) -> str:
    rec = tool_results.get("check_recognition", {})
    return f"""## 🔍 Recognition Failure Diagnosis

**Recognition System Status:**
- Model loaded: {'✅' if rec.get('model_loaded') else '❌'}
- FAISS index vectors: {rec.get('index_vectors', 'N/A')}
- Avg confidence: {rec.get('avg_confidence', 'N/A')}
- Quality gate rejection rate: {rec.get('quality_gate_rejection_rate', 'N/A')}
- Faces below threshold: {rec.get('faces_below_threshold', 'N/A')}

### Diagnosis Steps:

#### 1. Check FAISS Index
The index has **{rec.get('index_vectors', 0)} vectors**. If this is 0 or doesn't match your enrolled student count, the index needs to be rebuilt.

```bash
# Verify index
python -c "import faiss; idx = faiss.read_index('data/student_index.faiss'); print(f'Vectors: {{idx.ntotal}}')"
```

#### 2. Cosine Threshold Too High
Current threshold: **{rec.get('faiss_threshold', 'N/A')}**

If this is above 0.5, many legitimate matches will be rejected. Recommended range: **0.35-0.50**.

```yaml
# config/edge_config.yaml
faiss:
  cosine_threshold: 0.40  # Lower from {rec.get('faiss_threshold', 0.45)}
```

#### 3. Quality Gate Rejecting Too Many Crops
Rejection rate is **{rec.get('quality_gate_rejection_rate', 0)*100:.0f}%**. If this is above 30%, the quality gate may be too strict.

```yaml
# Relax quality requirements
quality_gate:
  min_quality_score: 0.25    # Lower from 0.3
  min_face_size: 64          # Lower from 80
  max_blur_score: 150        # Raise from 100
```

#### 4. Embedding Model Issues
- Verify model produces valid 512-dim embeddings (not zeros/NaN)
- Check if face alignment landmarks are accurate
- Verify input normalization matches training preprocessing

#### 5. Student Map Verification
Ensure enrolled students have embeddings in the index:
```bash
python scripts/verify_enrollments.py --index data/student_index.faiss --map data/student_map.json
```
"""


def _generate_tracking_response(tool_results: dict) -> str:
    tracking = tool_results.get("check_tracking", {})
    return f"""## 🎯 Tracking Diagnosis (ByteTrack)

**Current Status:**
- Active tracks: {tracking.get('active_tracks', 'N/A')}
- ID switch rate: {tracking.get('id_switch_rate', 'N/A')}
- Avg track duration: {tracking.get('avg_track_duration_frames', 'N/A')} frames
- Tracks created/minute: {tracking.get('tracks_created_last_minute', 'N/A')}
- Tracks lost/minute: {tracking.get('tracks_lost_last_minute', 'N/A')}

### Common Tracking Issues:

#### ID Switching (same person gets multiple IDs)
ID switch rate: **{tracking.get('id_switch_rate', 0)}**
{'⚠️ High ID switch rate!' if tracking.get('id_switch_rate', 0) > 0.05 else '✅ ID switch rate is acceptable.'}

**Fix:** Increase track buffer and lower match threshold:
```yaml
tracker:
  track_buffer: 45        # Increase from {tracking.get('track_buffer', 30)} (keeps lost tracks longer)
  match_thresh: 0.7       # Lower from {tracking.get('match_thresh', 0.8)} (easier re-association)
  track_thresh: 0.4       # Lower from {tracking.get('track_thresh', 0.5)} (lower birth threshold)
```

#### Tracks Dying Too Quickly
If `tracks_lost_last_minute` >> `tracks_created_last_minute`:
- Increase `tracker.track_buffer` (frames before track termination)
- Lower detection confidence to maintain tracking continuity
- Check if detection frame skip is too aggressive

#### Ghost Tracks (tracking non-existent faces)
If `active_tracks` is much higher than actual people:
- Raise `tracker.track_thresh` to 0.6+
- Raise detection `conf_threshold` to reduce false positives
- Add minimum detection size filter
"""


def _generate_event_response(tool_results: dict) -> str:
    events = tool_results.get("check_event_transmission", {})
    response = f"""## 📡 Event Transmission Status

**Connection Status:**
- Redis connected: {'✅' if events.get('redis_connected') else '❌ DISCONNECTED'}
- Last successful event: {events.get('last_successful_event', 'N/A')}
- Offline queue depth: {events.get('offline_queue_depth', 0)}

**Delivery Stats:**
- Events sent: {events.get('events_sent_total', 0)}
- Events failed: {events.get('events_failed_total', 0)}
- Avg delivery latency: {events.get('avg_delivery_latency_ms', 0)}ms

"""
    if not events.get("redis_connected"):
        response += """### ❌ Redis Connection Issue

The edge node cannot reach the Redis server. Events are being queued locally.

**Immediate Actions:**
1. Check Redis server connectivity:
   ```bash
   redis-cli -h {host} -p 6379 ping
   ```

2. Check network connectivity:
   ```bash
   ping {host}
   nc -zv {host} 6379
   ```

3. Check Redis configuration:
   ```yaml
   redis:
     host: {host}
     port: 6379
     password: <check if auth required>
     max_retries: 5
     retry_delay_seconds: 2
   ```

4. HTTP fallback should be handling events in the meantime.

**Queue Management:**
The offline queue has {queue} events pending. Once Redis reconnects, these will be drained automatically.
If the queue exceeds 100MB, oldest events are dropped. Monitor via:
```
smartclass_offline_queue_depth
```
""".format(
            host=events.get("redis_host", "192.168.1.100"),
            queue=events.get("offline_queue_depth", 0),
        )
    else:
        lat = events.get("avg_delivery_latency_ms", 0)
        rate = (
            events.get("events_failed_total", 0)
            / max(events.get("events_sent_total", 1), 1)
            * 100
        )
        lat_msg = "within normal range" if lat < 30 else "elevated - check network"
        rate_msg = (
            "✅"
            if (
                events.get("events_failed_total", 0)
                / max(events.get("events_sent_total", 1), 1)
            )
            < 0.02
            else "⚠️ Above 2% threshold"
        )

        response += f"""### ✅ Redis Connected

Event delivery is functioning normally. 

**Performance Notes:**
- Delivery latency {lat}ms is {lat_msg}
- Failure rate: {rate:.1f}% {rate_msg}
"""
    return response


def _generate_error_response(tool_results: dict) -> str:
    errors = tool_results.get("get_error_log", [])
    response = "## 📋 Recent Error Log\n\n"
    if errors:
        for e in errors:
            icon = (
                "🔴"
                if e["level"] == "ERROR"
                else "🟡" if e["level"] == "WARN" else "🔵"
            )
            response += (
                f"{icon} **[{e['timestamp']}]** `{e['component']}`: {e['message']}\n\n"
            )

        response += "\n### Analysis\n\n"
        error_components = [e["component"] for e in errors if e["level"] == "ERROR"]
        warn_components = [e["component"] for e in errors if e["level"] == "WARN"]

        if "event_sender" in error_components:
            response += "- **Event Sender errors** detected — check Redis connectivity and HTTP fallback\n"
        if "recognizer" in warn_components:
            response += "- **Recognizer warnings** — quality gate is rejecting crops. Consider relaxing thresholds or improving lighting\n"
        if "tracker" in warn_components:
            response += "- **Tracker warnings** — tracks being lost. May need to increase `track_buffer`\n"
    else:
        response += "✅ No recent errors found. System is operating normally.\n"
    return response


def _generate_config_response(tool_results: dict) -> str:
    config = tool_results.get("get_config", {})
    return f"""## ⚙️ Current Configuration

```yaml
# config/edge_config.yaml (key sections)

pipeline:
  detect_every_n_frames: {config.get('pipeline', {}).get('detect_every_n_frames', 'N/A')}
  recognize_every_n_frames: {config.get('pipeline', {}).get('recognize_every_n_frames', 'N/A')}
  idle_mode:
    enabled: {config.get('pipeline', {}).get('idle_mode', {}).get('enabled', 'N/A')}
    timeout_seconds: {config.get('pipeline', {}).get('idle_mode', {}).get('timeout_seconds', 'N/A')}

models:
  detector:
    path: {config.get('models', {}).get('detector', {}).get('path', 'N/A')}
    conf_threshold: {config.get('models', {}).get('detector', {}).get('conf_threshold', 'N/A')}
    nms_threshold: {config.get('models', {}).get('detector', {}).get('nms_threshold', 'N/A')}
  recognizer:
    path: {config.get('models', {}).get('recognizer', {}).get('path', 'N/A')}
    embedding_dim: {config.get('models', {}).get('recognizer', {}).get('embedding_dim', 'N/A')}

faiss:
  cosine_threshold: {config.get('faiss', {}).get('cosine_threshold', 'N/A')}
  nprobe: {config.get('faiss', {}).get('nprobe', 'N/A')}

tracker:
  track_thresh: {config.get('tracker', {}).get('track_thresh', 'N/A')}
  track_buffer: {config.get('tracker', {}).get('track_buffer', 'N/A')}
  match_thresh: {config.get('tracker', {}).get('match_thresh', 'N/A')}

identity:
  min_evidence_count: {config.get('identity', {}).get('min_evidence_count', 'N/A')}
  consensus_threshold: {config.get('identity', {}).get('consensus_threshold', 'N/A')}
  cooldown_seconds: {config.get('identity', {}).get('cooldown_seconds', 'N/A')}

quality_gate:
  min_face_size: {config.get('quality_gate', {}).get('min_face_size', 'N/A')}
  min_quality_score: {config.get('quality_gate', {}).get('min_quality_score', 'N/A')}
```

Need help tuning any specific parameter? Ask about:
- Detection thresholds (sensitivity vs false positives)
- Recognition thresholds (miss rate vs false accepts)
- Tracking parameters (stability vs responsiveness)
- Quality gate (thoroughness vs coverage)
"""


def _generate_identity_response(tool_results: dict) -> str:
    identity = tool_results.get("check_identity_engine", {})
    return f"""## 🧠 Identity Evidence Engine Status

**Configuration:**
- Min evidence count: {identity.get('min_evidence_count', 'N/A')} (frames needed before decision)
- Consensus threshold: {identity.get('consensus_threshold', 'N/A')} (agreement required)
- Cooldown: {identity.get('cooldown_seconds', 'N/A')}s (prevents duplicate events)

**Performance:**
- Pending identities: {identity.get('pending_identities', 0)} (accumulating evidence)
- Resolved last minute: {identity.get('resolved_last_minute', 0)}
- Avg evidence per resolution: {identity.get('avg_evidence_per_resolution', 'N/A')}
- Avg confidence at resolution: {identity.get('avg_confidence_at_resolution', 'N/A')}
- Cooldown-blocked events: {identity.get('cooldown_blocked_events', 0)}

### How It Works

The Identity Evidence Engine prevents false attendance by requiring multiple consistent recognition results before confirming identity:

1. **Evidence Collection**: Each recognition attempt adds a weighted sample to the track's evidence pool
2. **Quality Weighting**: Higher quality face crops contribute more weight
3. **Consensus Check**: Once `min_evidence_count` samples exist AND the top identity has ≥ `consensus_threshold` agreement, identity is resolved
4. **Cooldown**: After resolution, the same identity won't trigger another event for `cooldown_seconds`

### Tuning Guide

| Scenario | Adjustment |
|----------|-----------|
| Missing attendance (too strict) | Lower `consensus_threshold` to 0.65 or `min_evidence_count` to 2 |
| False attendance (too lenient) | Raise `consensus_threshold` to 0.85 or `min_evidence_count` to 5 |
| Duplicate events | Increase `cooldown_seconds` |
| Slow resolution | Decrease `min_evidence_count` or `recognize_every_n_frames` |
"""


def _generate_overview_response(tool_results: dict) -> str:
    status = tool_results.get("get_pipeline_status", {})
    metrics = tool_results.get("get_metrics", {})

    return f"""## 📍 Edge Node Status Overview

**Pipeline:** {'🟢 Running' if status.get('status') == 'running' else '🔴 Stopped'}
**Uptime:** {status.get('uptime_hours', 'N/A')} hours
**FPS:** {metrics.get('smartclass_edge_fps', 'N/A')}

### Component Health
| Component | Status |
|-----------|--------|
| Camera | {'✅ Active' if status.get('camera_active') else '❌ Inactive'} |
| Detector (SCRFD) | {'✅ Loaded' if status.get('detector_loaded') else '❌ Not loaded'} |
| Recognizer (MFN) | {'✅ Loaded' if status.get('recognizer_loaded') else '❌ Not loaded'} |
| FAISS Index | {'✅ Loaded (' + str(status.get('faiss_index_vectors', 0)) + ' vectors)' if status.get('faiss_index_loaded') else '❌ Not loaded'} |
| Redis | {'✅ Connected' if status.get('redis_connected') else '⚠️ Disconnected (using fallback)'} |

### Key Metrics
- Detection latency: {metrics.get('smartclass_detection_latency_ms', 'N/A')}ms
- Recognition latency: {metrics.get('smartclass_recognition_latency_ms', 'N/A')}ms
- Active tracks: {metrics.get('smartclass_tracking_active_tracks', 'N/A')}
- CPU temp: {metrics.get('smartclass_cpu_temp_celsius', 'N/A')}°C
- Memory: {metrics.get('smartclass_memory_usage_percent', 'N/A')}%
- Offline queue: {metrics.get('smartclass_offline_queue_depth', 'N/A')} events

### Recent Activity
- Last recognition: {status.get('last_recognition_event', 'N/A')}
- Faces detected: {metrics.get('smartclass_faces_detected_total', 'N/A')}
- Faces recognized: {metrics.get('smartclass_faces_recognized_total', 'N/A')}

What would you like to investigate further? I can help with:
- 🔧 Pipeline performance optimization
- 🔍 Detection/recognition troubleshooting
- 🎯 Tracking issues
- 📡 Event transmission debugging
- ⚙️ Configuration tuning
"""
