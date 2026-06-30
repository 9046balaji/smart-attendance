import os
import subprocess

from smolagents import Tool


class TroubleshootingTool(Tool):
    name = "troubleshoot"
    description = """Diagnose and troubleshoot common SmartClass deployment issues.
Analyzes logs, checks common failure patterns, and suggests resolutions.
Common issues: container restart loops, connection failures, OOM kills, blank pages, high latency."""
    inputs = {
        "issue": {
            "type": "string",
            "description": "Describe the issue or use a preset: 'api_crash', 'redis_connection', 'blank_page', 'oom', 'high_latency', 'edge_unreachable', 'migration_failed'",
        },
        "service": {
            "type": "string",
            "description": "Affected service: api, edge, frontend, redis, postgres, api_worker",
            "nullable": True,
        },
        "log_lines": {
            "type": "integer",
            "description": "Number of recent log lines to analyze. Default: 50",
            "nullable": True,
        },
    }
    output_type = "string"

    KNOWN_ISSUES = {
        "api_crash": {
            "title": "API Container Keeps Restarting",
            "diagnosis": [
                "Check container logs: `docker compose logs --tail=50 api`",
                "Verify DATABASE_URL is correct and postgres is healthy",
                "Check if migrations have been applied: `alembic current`",
                "Verify JWT_SECRET_KEY is set in environment",
                "Check port 8000 is not already in use",
            ],
            "common_causes": [
                "DATABASE_URL missing or malformed",
                "PostgreSQL container not ready (race condition)",
                "Missing migrations — tables don't exist",
                "Import error in application code",
            ],
            "resolution": [
                "1. Check postgres health: `docker compose ps postgres`",
                "2. Run migrations: `docker compose exec api alembic upgrade head`",
                "3. Verify env: `docker compose config | grep DATABASE`",
                "4. Add depends_on with health check in docker-compose.yml",
            ],
        },
        "redis_connection": {
            "title": "Edge Node Can't Connect to Redis",
            "diagnosis": [
                "Check Redis container: `docker compose ps redis`",
                "Test connectivity: `redis-cli -h <host> ping`",
                "Verify REDIS_URL in edge config",
                "Check network: `docker network ls` and `docker network inspect`",
            ],
            "common_causes": [
                "Redis container not running",
                "Wrong REDIS_URL (hostname mismatch)",
                "Network isolation — edge not on same Docker network",
                "Redis password mismatch",
                "Firewall blocking port 6379",
            ],
            "resolution": [
                "1. Start Redis: `docker compose up -d redis`",
                "2. Check logs: `docker compose logs redis`",
                "3. Verify network: `docker compose exec edge redis-cli -h redis ping`",
                "4. If external edge: open port 6379 and set REDIS_URL to host IP",
            ],
        },
        "blank_page": {
            "title": "Frontend Shows Blank Page",
            "diagnosis": [
                "Open browser DevTools → Console for JS errors",
                "Check VITE_API_URL was set at BUILD time (not runtime)",
                "Verify nginx serves index.html for all routes (SPA)",
                "Check API connectivity from browser",
            ],
            "common_causes": [
                "VITE_API_URL not set during `docker build`",
                "API CORS not allowing frontend origin",
                "nginx misconfiguration — not routing to index.html",
                "JS bundle path wrong in production",
            ],
            "resolution": [
                "1. Rebuild: `docker compose build --build-arg VITE_API_URL=http://localhost:8000 frontend`",
                "2. Check CORS_ORIGINS includes frontend URL",
                "3. Verify nginx conf has `try_files $uri /index.html`",
                "4. Check: `curl -I http://localhost:5173`",
            ],
        },
        "oom": {
            "title": "Container OOM Killed",
            "diagnosis": [
                "Check: `docker inspect <container> | grep OOMKilled`",
                "Monitor memory: `docker stats`",
                "Check FAISS index size: `ls -lh data/faiss_indexes/`",
                "Check model memory usage",
            ],
            "common_causes": [
                "FAISS index too large for container memory limit",
                "Memory leak in recognition pipeline",
                "Too many concurrent inference requests",
                "No memory limit set → kills host",
            ],
            "resolution": [
                "1. Increase memory limit in docker-compose.yml: `mem_limit: 4g`",
                "2. Use IVF FAISS index instead of Flat for large datasets",
                "3. Quantize models: `python scripts/quantize_models.py`",
                "4. Add swap: `memswap_limit: 6g`",
            ],
        },
        "high_latency": {
            "title": "High Recognition Latency",
            "diagnosis": [
                "Check Prometheus: `smartclass_recognition_latency_seconds`",
                "Monitor FPS: `smartclass_fps`",
                "Check CPU temp: `node_cpu_temperature_celsius`",
                "Check concurrent faces in frame",
            ],
            "common_causes": [
                "CPU thermal throttling",
                "Model too heavy for edge hardware",
                "Too many faces being processed simultaneously",
                "FAISS index not optimized (using Flat instead of IVF)",
            ],
            "resolution": [
                "1. Check thermals: clean fans, improve airflow",
                "2. Use quantized model: INT8 or FP16",
                "3. Reduce max concurrent faces in edge_config.yaml",
                "4. Optimize FAISS: rebuild with IVF index type",
                "5. Consider skip-frame strategy for lower-power devices",
            ],
        },
        "edge_unreachable": {
            "title": "Edge Node Unreachable from Prometheus",
            "diagnosis": [
                "Check if edge container is running on the node",
                "Verify port 9100 is exposed and not firewalled",
                "Check Prometheus targets: `http://prometheus:9090/targets`",
                "Test from Prometheus host: `curl http://<edge_ip>:9100/metrics`",
            ],
            "common_causes": [
                "Edge container crashed or stopped",
                "Port 9100 not exposed in container",
                "Firewall blocking between Prometheus and edge",
                "Wrong IP in prometheus.yml scrape config",
                "Edge node powered off or network disconnected",
            ],
            "resolution": [
                "1. SSH to edge node, check: `docker ps | grep smartclass`",
                "2. Restart if needed: `docker restart smartclass-edge`",
                "3. Verify port: `docker port smartclass-edge`",
                "4. Check firewall: `sudo ufw status` / `iptables -L`",
                "5. Update prometheus.yml if IP changed",
            ],
        },
        "migration_failed": {
            "title": "Database Migration Failed",
            "diagnosis": [
                "Check alembic output for specific error",
                "Verify database connection: `alembic current`",
                "Check for conflicting migrations: `alembic branches`",
                "Look for pending schema changes",
            ],
            "common_causes": [
                "Database not reachable during migration",
                "Conflicting migration branches (multiple developers)",
                "Table/column already exists (partial migration)",
                "Async SQLAlchemy not configured properly for Alembic",
            ],
            "resolution": [
                "1. Check connection: `docker compose exec api alembic current`",
                "2. For conflicts: `alembic merge heads -m 'merge'`",
                "3. For partial: manually fix DB state, stamp: `alembic stamp <rev>`",
                "4. Always backup before prod migrations: `pg_dump smartclass > backup.sql`",
            ],
        },
    }

    PROJECT_DIR = os.environ.get("SMARTCLASS_PROJECT_DIR", "/opt/smartclass")

    def forward(self, issue: str, service: str = "", log_lines: int = 50) -> str:
        issue_key = issue.strip().lower().replace(" ", "_").replace("-", "_")
        log_lines = log_lines or 50

        # Check if it's a known issue
        if issue_key in self.KNOWN_ISSUES:
            info = self.KNOWN_ISSUES[issue_key]
            output = [f"🔧 **{info['title']}**\n"]
            output.append("**Diagnosis Steps:**")
            for step in info["diagnosis"]:
                output.append(f"  1. {step}")
            output.append("\n**Common Causes:**")
            for cause in info["common_causes"]:
                output.append(f"  - {cause}")
            output.append("\n**Resolution:**")
            for step in info["resolution"]:
                output.append(f"  {step}")
            return "\n".join(output)

        # Try to get logs for the service if specified
        if service:
            try:
                result = subprocess.run(
                    ["docker", "compose", "logs", "--tail", str(log_lines), service],
                    capture_output=True,
                    text=True,
                    cwd=self.PROJECT_DIR,
                    timeout=15,
                )
                logs = result.stdout + result.stderr

                output = [f"🔍 **Troubleshooting: {issue}**\n"]
                output.append(
                    f"**Recent logs for `{service}` (last {log_lines} lines):**\n"
                )
                output.append(f"```\n{logs[:3000]}\n```\n")
                output.append("**Analysis:** Look for:")
                output.append("  - `ERROR` or `CRITICAL` level messages")
                output.append("  - Connection refused errors")
                output.append("  - ImportError / ModuleNotFoundError")
                output.append("  - OOM or memory-related messages")
                output.append("  - Permission denied errors")
                return "\n".join(output)
            except Exception:
                pass

        # Generic troubleshooting guide
        return f"""🔍 **Troubleshooting: {issue}**

**General Diagnostic Steps:**
1. Check container status: `docker compose ps`
2. View logs: `docker compose logs --tail=50 {service or '<service>'}`
3. Check resource usage: `docker stats`
4. Verify environment: `docker compose config`
5. Test connectivity between services

**Known Issue Presets** (use as 'issue' parameter):
- `api_crash` — API container restart loop
- `redis_connection` — Edge can't reach Redis
- `blank_page` — Frontend shows nothing
- `oom` — Container killed by OOM
- `high_latency` — Slow recognition
- `edge_unreachable` — Prometheus can't scrape edge
- `migration_failed` — Alembic migration errors

Provide more details or use a preset for specific guidance."""
