import json
import subprocess

from smolagents import Tool


class HealthCheckTool(Tool):
    name = "health_check"
    description = """Check the health of SmartClass services.
Can check individual services or run a full system health check.
Services: api (port 8000), edge (port 9100), redis (port 6379), postgres (port 5432), prometheus (port 9090), frontend (port 5173).
Returns status of each service with diagnostics."""
    inputs = {
        "target": {
            "type": "string",
            "description": "Service to check: 'all', 'api', 'edge', 'redis', 'postgres', 'prometheus', 'frontend'",
            "nullable": True,
        },
        "host": {
            "type": "string",
            "description": "Host address. Default: 'localhost'",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(self, target: str = "all", host: str = "localhost") -> str:

        host = host or "localhost"
        target = (target or "all").strip().lower()
        results = []

        checks = {
            "api": lambda: self._check_http(f"http://{host}:8000/health", "API Server"),
            "edge": lambda: self._check_http(
                f"http://{host}:9100/metrics", "Edge Node"
            ),
            "redis": lambda: self._check_redis(host),
            "postgres": lambda: self._check_postgres(host),
            "prometheus": lambda: self._check_http(
                f"http://{host}:9090/-/healthy", "Prometheus"
            ),
            "frontend": lambda: self._check_http(f"http://{host}:5173", "Frontend"),
        }

        if target == "all":
            results.append("🏥 **SmartClass System Health Check**\n")
            for _name, check_fn in checks.items():
                results.append(check_fn())
        elif target in checks:
            results.append(checks[target]())
        else:
            return f"❌ Unknown target '{target}'. Use: all, api, edge, redis, postgres, prometheus, frontend"

        return "\n".join(results)

    def _check_http(self, url: str, name: str) -> str:
        import requests

        try:
            resp = requests.get(url, timeout=5)
            if resp.ok:
                body = ""
                try:
                    body = f" — {json.dumps(resp.json())}"
                except Exception:
                    body = f" — {resp.status_code} OK"
                return f"✅ **{name}**: Healthy{body}"
            else:
                return f"❌ **{name}**: HTTP {resp.status_code}"
        except requests.ConnectionError:
            return f"❌ **{name}**: Connection refused at {url}"
        except requests.Timeout:
            return f"⚠️ **{name}**: Timeout (>5s)"
        except Exception as e:
            return f"❌ **{name}**: {e!s}"

    def _check_redis(self, host: str) -> str:
        try:
            result = subprocess.run(
                ["redis-cli", "-h", host, "ping"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if "PONG" in result.stdout:
                return "✅ **Redis**: PONG (healthy)"
            else:
                return f"❌ **Redis**: {result.stdout.strip() or result.stderr.strip()}"
        except FileNotFoundError:
            return "⚠️ **Redis**: redis-cli not available, cannot check"
        except Exception as e:
            return f"❌ **Redis**: {e!s}"

    def _check_postgres(self, host: str) -> str:
        try:
            result = subprocess.run(
                ["pg_isready", "-h", host, "-p", "5432"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                return "✅ **PostgreSQL**: Accepting connections"
            else:
                return f"❌ **PostgreSQL**: {result.stdout.strip() or result.stderr.strip()}"
        except FileNotFoundError:
            return "⚠️ **PostgreSQL**: pg_isready not available, cannot check"
        except Exception as e:
            return f"❌ **PostgreSQL**: {e!s}"
