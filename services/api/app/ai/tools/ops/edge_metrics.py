"""
Edge Node Diagnostics Tool.

Replaces the simulated EdgeNodeState with real HTTP queries to the
Prometheus `/metrics` endpoint on the edge nodes.
"""

import httpx
from smolagents import Tool
from sqlalchemy import text


class EdgeNodeMetricsTool(Tool):
    name = "edge_node_metrics"
    description = """Fetch real-time metrics from a specific edge node.
Returns CPU temp, memory usage, FPS, and face recognition latency."""
    inputs = {
        "device_id": {
            "type": "string",
            "description": "The unique device ID of the edge node (e.g., 'edge-room-101')",
        }
    }
    output_type = "string"

    def forward(self, device_id: str) -> str:
        # In a real async environment we'd use async db sessions.
        # Since tools run synchronously inside the threadpool worker,
        # we connect to the DB synchronously here, or use httpx to hit our own API.
        
        # We need the edge node's IP. Since we're in a sync context but our app is async,
        # we can use a direct blocking psycopg2 or sqlalchemy connection, or just assume
        # a naming convention / internal DNS for docker. 
        # For simplicity, we'll assume the hostname is the device_id.
        
        try:
            url = f"http://{device_id}:9100/metrics"
            resp = httpx.get(url, timeout=3.0)
            if resp.status_code == 200:
                # Basic parsing of Prometheus metrics
                lines = resp.text.split("\n")
                metrics = []
                for line in lines:
                    if line.startswith("node_cpu_temperature_celsius") or \
                       line.startswith("smartclass_fps") or \
                       line.startswith("smartclass_recognition_latency_seconds"):
                        metrics.append(line)
                if not metrics:
                    return f"✅ Node {device_id} is reachable, but no specific smartclass metrics found.\n(Total metrics lines: {len(lines)})"
                return "\n".join(metrics)
            else:
                return f"❌ HTTP {resp.status_code} from {device_id}"
        except httpx.ConnectError:
            return f"❌ Connection refused. Node {device_id} is unreachable or not running the metrics exporter."
        except httpx.TimeoutException:
            return f"⚠️ Timeout trying to reach node {device_id}."
        except Exception as e:
            return f"❌ Error: {e!s}"
