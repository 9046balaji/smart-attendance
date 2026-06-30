import os

from smolagents import Tool


class PrometheusQueryTool(Tool):
    name = "prometheus_query"
    description = """Query Prometheus metrics for the SmartClass system.
Use PromQL queries to check system health, resource usage, and alert status.
Common metrics: smartclass_fps, node_cpu_temperature_celsius, node_memory_MemAvailable_bytes,
smartclass_recognition_latency_seconds, smartclass_offline_queue_size.
Can also check active alerts and targets status."""
    inputs = {
        "query": {
            "type": "string",
            "description": "PromQL query string. Examples: 'up', 'smartclass_fps', 'node_cpu_temperature_celsius', 'ALERTS{alertstate=\"firing\"}'",
        },
        "query_type": {
            "type": "string",
            "description": "Type of query: 'instant' for current value, 'range' for time series, 'alerts' for active alerts, 'targets' for scrape targets status.",
            "nullable": True,
        },
        "duration": {
            "type": "string",
            "description": "Time range for range queries, e.g. '1h', '30m', '6h'. Default: '1h'.",
            "nullable": True,
        },
    }
    output_type = "string"

    def setup(self):
        self.base_url = os.environ.get("PROMETHEUS_URL", "http://localhost:9090")

    def forward(
        self, query: str, query_type: str = "instant", duration: str = "1h"
    ) -> str:
        import requests

        query_type = (query_type or "instant").strip().lower()
        duration = duration or "1h"

        print(f"[prometheus_query] type={query_type}, query={query}")

        try:
            if query_type == "alerts":
                resp = requests.get(f"{self.base_url}/api/v1/alerts", timeout=10)
            elif query_type == "targets":
                resp = requests.get(f"{self.base_url}/api/v1/targets", timeout=10)
            elif query_type == "range":
                import time

                end = time.time()
                # Parse duration
                multiplier = {"s": 1, "m": 60, "h": 3600, "d": 86400}
                unit = duration[-1]
                value = int(duration[:-1])
                seconds = value * multiplier.get(unit, 3600)
                start = end - seconds

                resp = requests.get(
                    f"{self.base_url}/api/v1/query_range",
                    params={"query": query, "start": start, "end": end, "step": "60"},
                    timeout=10,
                )
            else:
                resp = requests.get(
                    f"{self.base_url}/api/v1/query",
                    params={"query": query},
                    timeout=10,
                )

            if not resp.ok:
                return_value = (
                    f"❌ Prometheus returned HTTP {resp.status_code}: {resp.text[:500]}"
                )
            else:
                data = resp.json()
                if data.get("status") != "success":
                    return_value = (
                        f"❌ Query failed: {data.get('error', 'Unknown error')}"
                    )
                else:
                    result = data.get("data", {})
                    # Format results nicely
                    if query_type == "alerts":
                        alerts = result.get("alerts", [])
                        if not alerts:
                            return_value = "✅ No active alerts"
                        else:
                            lines = ["⚠️ Active Alerts:"]
                            for a in alerts:
                                lines.append(
                                    f"  - [{a.get('labels', {}).get('severity', '?')}] {a.get('labels', {}).get('alertname', '?')}: {a.get('annotations', {}).get('summary', '')}"
                                )
                            return_value = "\n".join(lines)
                    elif query_type == "targets":
                        targets = result.get("activeTargets", [])
                        lines = ["📡 Scrape Targets:"]
                        for t in targets:
                            status_icon = "✅" if t.get("health") == "up" else "❌"
                            lines.append(
                                f"  {status_icon} {t.get('labels', {}).get('job', '?')} ({t.get('scrapeUrl', '?')}) - {t.get('health')}"
                            )
                        return_value = "\n".join(lines)
                    else:
                        results = result.get("result", [])
                        if not results:
                            return_value = "Info: Query returned no results"
                        else:
                            lines = [f"📊 Query: `{query}`"]
                            for r in results[:20]:  # Limit output
                                metric = r.get("metric", {})
                                value = r.get("value", [None, None])
                                label_str = ", ".join(
                                    f"{k}={v}"
                                    for k, v in metric.items()
                                    if k != "__name__"
                                )
                                lines.append(
                                    f"  {metric.get('__name__', '')} {{{label_str}}}: {value[1] if len(value) > 1 else value}"
                                )
                            return_value = "\n".join(lines)

        except requests.ConnectionError:
            return_value = (
                f"❌ Cannot connect to Prometheus at {self.base_url}. Is it running?"
            )
        except Exception as e:
            return_value = f"❌ Error querying Prometheus: {e!s}"

        return return_value
