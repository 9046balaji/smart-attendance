import os
import sys
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add ops-agent directories to path so we can import the tools
AGENT_ROOT = Path(__file__).parent.parent.parent / "agents" / "smartclass-ops-agent"

# Save original sys.path and sys.modules
orig_sys_path = list(sys.path)
orig_src_modules = {}
for k in list(sys.modules.keys()):
    if k == "src" or k.startswith("src."):
        orig_src_modules[k] = sys.modules.pop(k)

# Set path priority for this agent's structure
sys.path = [str(AGENT_ROOT), str(AGENT_ROOT / "src")] + orig_sys_path

try:
    from src.tools.cicd_pipeline import CICDPipelineTool
    from src.tools.database import DatabaseMigrationTool
    from src.tools.docker_compose import DockerComposeTool
    from src.tools.edge_deployment import EdgeDeploymentTool
    from src.tools.environment import EnvironmentConfigTool
    from src.tools.health_check import HealthCheckTool
    from src.tools.prometheus import PrometheusQueryTool
    from src.tools.troubleshooting import TroubleshootingTool
    
    # Load app.py dynamically under a unique name to avoid conflicts with services.app
    spec = importlib.util.spec_from_file_location("ops_agent_app", str(AGENT_ROOT / "app.py"))
    ops_agent_app = importlib.util.module_from_spec(spec)
    sys.modules["ops_agent_app"] = ops_agent_app
    spec.loader.exec_module(ops_agent_app)
    create_agent = ops_agent_app.create_agent
finally:
    # Always restore original sys.path and sys.modules to prevent cross-test pollution
    sys.path = orig_sys_path
    # Clear the temporary agent's src module from cache
    for k in list(sys.modules.keys()):
        if k == "src" or k.startswith("src."):
            sys.modules.pop(k, None)
    # Restore original src modules
    for k, mod in orig_src_modules.items():
        sys.modules[k] = mod


# ── HealthCheckTool Tests ─────────────────────────────────────────────────────

def test_health_check_all():
    """Test health check all with simulated HTTP, Redis, and Postgres checks."""
    tool = HealthCheckTool()
    
    with patch("requests.get") as mock_get, \
         patch("subprocess.run") as mock_run:
        
        # Mock requests.get for API, Prometheus, and Frontend
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"status": "ok"}
        mock_get.return_value = mock_resp
        
        # Mock subprocess.run for Redis and Postgres
        mock_redis_res = MagicMock()
        mock_redis_res.stdout = "PONG"
        
        mock_pg_res = MagicMock()
        mock_pg_res.returncode = 0
        mock_pg_res.stdout = "Accepting connections"
        
        mock_run.side_effect = [mock_redis_res, mock_pg_res]
        
        report = tool.forward(target="all")
        assert "🏥 **SmartClass System Health Check**" in report
        assert "✅ **API Server**: Healthy" in report
        assert "✅ **Redis**: PONG (healthy)" in report
        assert "✅ **PostgreSQL**: Accepting connections" in report


def test_health_check_unknown_target():
    tool = HealthCheckTool()
    report = tool.forward(target="invalid_target")
    assert "Unknown target" in report


# ── CICDPipelineTool Tests ────────────────────────────────────────────────────

def test_cicd_pipeline_status_gh_available():
    tool = CICDPipelineTool()
    
    with patch("subprocess.run") as mock_run:
        mock_res = MagicMock()
        mock_res.returncode = 0
        mock_res.stdout = "run 1: success\nrun 2: success"
        mock_run.return_value = mock_res
        
        report = tool.forward(action="status")
        assert "Recent Pipeline Runs" in report
        assert "run 1: success" in report


def test_cicd_pipeline_destructive_requires_confirmation():
    tool = CICDPipelineTool()
    report = tool.forward(action="trigger_build", confirm=False)
    assert "requires confirmation" in report


def test_cicd_pipeline_trigger_build_with_confirmation():
    tool = CICDPipelineTool()
    with patch("subprocess.run") as mock_run:
        mock_res = MagicMock()
        mock_res.returncode = 0
        mock_res.stdout = "Created workflow run"
        mock_run.return_value = mock_res
        
        report = tool.forward(action="trigger_build", confirm=True)
        assert "Created workflow run" in report or "Triggered" in report


# ── DockerComposeTool Tests ───────────────────────────────────────────────────

def test_docker_compose_ps():
    tool = DockerComposeTool()
    with patch("subprocess.run") as mock_run:
        mock_res = MagicMock()
        mock_res.returncode = 0
        mock_res.stdout = "Name  Command  State  Ports"
        mock_res.stderr = ""
        mock_run.return_value = mock_res
        
        report = tool.forward(action="ps")
        assert "Name  Command  State  Ports" in report


def test_docker_compose_invalid_action():
    tool = DockerComposeTool()
    report = tool.forward(action="invalid_action")
    assert "Invalid action" in report


def test_docker_compose_unknown_service():
    tool = DockerComposeTool()
    report = tool.forward(action="up", service="invalid_service")
    assert "Unknown service" in report


# ── DatabaseMigrationTool Tests ───────────────────────────────────────────────

def test_database_migration_current():
    tool = DatabaseMigrationTool()
    with patch("subprocess.run") as mock_run:
        mock_res = MagicMock()
        mock_res.returncode = 0
        mock_res.stdout = "current revision: 1234abcd"
        mock_res.stderr = ""
        mock_run.return_value = mock_res
        
        report = tool.forward(command="current")
        assert "current revision: 1234abcd" in report


# ── EnvironmentConfigTool Tests ───────────────────────────────────────────────

def test_environment_config_show(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=postgresql://secret_url\nJWT_SECRET_KEY=supersecret\n", encoding="utf-8")
    
    tool = EnvironmentConfigTool()
    report = tool.forward(action="show", env_file_path=str(env_file))
    
    # Check that secrets are redacted
    assert "DATABASE_URL" in report
    assert "JWT_SECRET_KEY" in report
    assert "supersecret" not in report
    assert "redacted" in report.lower()


# ── EdgeDeploymentTool Tests ──────────────────────────────────────────────────

def test_edge_deployment_list_bundles(tmp_path):
    deploy_dir = tmp_path / "deploy"
    deploy_dir.mkdir()
    (deploy_dir / "AIML-3-A.zip").write_text("dummy", encoding="utf-8")
    
    tool = EdgeDeploymentTool()
    tool.DEPLOY_DIR = str(deploy_dir)
    
    report = tool.forward(action="list_bundles")
    assert "Available Bundles" in report
    assert "AIML-3-A.zip" in report


# ── PrometheusQueryTool Tests ─────────────────────────────────────────────────

def test_prometheus_query_alerts():
    tool = PrometheusQueryTool()
    tool.base_url = "http://mock-prometheus"
    
    with patch("requests.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "status": "success",
            "data": {
                "alerts": [
                    {
                        "labels": {"alertname": "SmartClassLowFPS", "severity": "warning"},
                        "annotations": {"summary": "Edge node FPS is low"}
                    }
                ]
            }
        }
        mock_get.return_value = mock_resp
        
        report = tool.forward(query="ALERTS", query_type="alerts")
        assert "Active Alerts" in report
        assert "SmartClassLowFPS" in report


# ── TroubleshootingTool Tests ─────────────────────────────────────────────────

def test_troubleshoot_api_crash():
    tool = TroubleshootingTool()
    report = tool.forward(issue="api_crash")
    assert "API Container Keeps Restarting" in report
    assert "DATABASE_URL" in report


# ── create_agent Test ─────────────────────────────────────────────────────────

def test_create_agent():
    with patch.dict(os.environ, {"MODEL_ID": "Qwen/Qwen2.5-72B-Instruct"}):
        agent = create_agent()
        assert agent is not None
        if isinstance(agent.tools, dict):
            tool_names = list(agent.tools.keys())
        else:
            tool_names = [t.name if hasattr(t, "name") else t for t in agent.tools]
        assert "docker_compose" in tool_names
        assert "health_check" in tool_names
        assert "troubleshoot" in tool_names
