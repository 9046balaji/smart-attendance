import os
import subprocess

from smolagents import Tool


class EdgeDeploymentTool(Tool):
    name = "edge_deployment"
    description = """Manage edge node deployments for SmartClass.
Actions: create_bundle (create deployment bundle for a section), list_bundles (show available bundles),
deploy_status (check deployment status), register_node (register new edge node).
Bundles contain FAISS indexes, student maps, edge config, and model files."""
    inputs = {
        "action": {
            "type": "string",
            "description": "One of: create_bundle, list_bundles, deploy_status, register_node, bundle_info",
        },
        "section": {
            "type": "string",
            "description": "Section key, e.g. 'AIML-3-A'. Required for create_bundle.",
            "nullable": True,
        },
        "node_id": {
            "type": "string",
            "description": "Edge node identifier. Required for deploy_status and register_node.",
            "nullable": True,
        },
        "node_address": {
            "type": "string",
            "description": "IP address or hostname of edge node. Required for register_node.",
            "nullable": True,
        },
    }
    output_type = "string"

    DEPLOY_DIR = os.environ.get("DEPLOY_DIR", "/opt/smartclass/data/deploy")
    SCRIPTS_DIR = os.environ.get("SCRIPTS_DIR", "/opt/smartclass/scripts")

    def forward(
        self, action: str, section: str = "", node_id: str = "", node_address: str = ""
    ) -> str:
        action = action.strip().lower()

        if action == "create_bundle":
            return self._create_bundle(section)
        elif action == "list_bundles":
            return self._list_bundles()
        elif action == "deploy_status":
            return self._deploy_status(node_id)
        elif action == "register_node":
            return self._register_node(node_id, node_address)
        elif action == "bundle_info":
            return self._bundle_info(section)
        else:
            return f"❌ Unknown action '{action}'. Use: create_bundle, list_bundles, deploy_status, register_node, bundle_info"

    def _create_bundle(self, section: str) -> str:
        if not section:
            return "❌ 'section' is required for create_bundle (e.g. 'AIML-3-A')"

        script = os.path.join(self.SCRIPTS_DIR, "create_deploy_bundle.py")
        if not os.path.exists(script):
            return f"❌ Bundle script not found: {script}"

        cmd = ["python", script, "--section", section]
        print(f"[edge_deployment] Creating bundle: {' '.join(cmd)}")

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if result.returncode == 0:
                return f"✅ Bundle created for section **{section}**\n\n{result.stdout}"
            else:
                return f"❌ Bundle creation failed:\n{result.stderr}"
        except subprocess.TimeoutExpired:
            return "⚠️ Bundle creation timed out (>5 min). Check data size."
        except Exception as e:
            return f"❌ Error: {e!s}"

    def _list_bundles(self) -> str:
        if not os.path.exists(self.DEPLOY_DIR):
            return f"Info: Deploy directory not found: {self.DEPLOY_DIR}"

        bundles = []
        for f in os.listdir(self.DEPLOY_DIR):
            full_path = os.path.join(self.DEPLOY_DIR, f)
            size_mb = (
                os.path.getsize(full_path) / (1024 * 1024)
                if os.path.isfile(full_path)
                else 0
            )
            bundles.append(
                f"  📦 {f} ({size_mb:.1f} MB)" if size_mb > 0 else f"  📁 {f}/"
            )

        if not bundles:
            return "Info: No bundles found in deploy directory"

        return f"📦 **Available Bundles** ({self.DEPLOY_DIR}):\n\n" + "\n".join(bundles)

    def _deploy_status(self, node_id: str) -> str:
        if not node_id:
            return "❌ 'node_id' is required for deploy_status"

        return f"""📡 **Edge Node Status: {node_id}**

To check live status:
1. Verify node is in Prometheus targets: query `up{{job="edge-{node_id}"}}`
2. Check metrics endpoint: `curl http://<node_ip>:9100/metrics`
3. View Docker container: `docker ps --filter name=smartclass-edge`

Use the `health_check` tool with the node's IP to test connectivity."""

    def _register_node(self, node_id: str, node_address: str) -> str:
        if not node_id or not node_address:
            return "❌ Both 'node_id' and 'node_address' are required for register_node"

        script = os.path.join(self.SCRIPTS_DIR, "register_edge_node.py")
        if not os.path.exists(script):
            return f"⚠️ Registration script not found: {script}\n\nManual registration steps:\n1. Add node to `monitoring/prometheus.yml` targets\n2. Add node to edge registry database\n3. Create edge_config.yaml for the node"

        cmd = ["python", script, "--node-id", node_id, "--address", node_address]
        print(f"[edge_deployment] Registering node: {' '.join(cmd)}")

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                return f"✅ Node **{node_id}** registered at {node_address}\n\n{result.stdout}"
            else:
                return f"❌ Registration failed:\n{result.stderr}"
        except Exception as e:
            return f"❌ Error: {e!s}"

    def _bundle_info(self, section: str) -> str:
        if not section:
            return "❌ 'section' is required for bundle_info"

        return f"""📦 **Bundle Contents for {section}**:

A deployment bundle includes:
- `faiss_index_{section}.bin` — FAISS vector index for face recognition
- `student_map_{section}.json` — Student ID → name/metadata mapping
- `edge_config.yaml` — Edge node configuration
- `models/` — Recognition model files (if updated)

**Deployment command (on edge node):**
```powershell
powershell -ExecutionPolicy Bypass -File scripts/apply_deploy_bundle.ps1 `
    -BundleZip data/deploy/latest_bundle.zip `
    -SectionKey {section} `
    -DataDir data
```"""
