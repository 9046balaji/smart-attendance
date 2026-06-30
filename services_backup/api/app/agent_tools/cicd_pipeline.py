import os
import subprocess

from smolagents import Tool


class CICDPipelineTool(Tool):
    name = "cicd_pipeline"
    description = """Manage CI/CD pipeline information for SmartClass.
Check pipeline status, view workflow configuration, trigger builds,
and inspect Docker image tags published to GHCR.
Uses GitHub Actions for CI/CD with stages: Python CI, Frontend CI, Docker Images.
IMPORTANT: Destructive actions require confirmation."""
    inputs = {
        "action": {
            "type": "string",
            "description": "One of: status (current pipeline status), config (show workflow config), images (list published images), trigger_info (show how to trigger), trigger_build (trigger new build - requires confirmation)",
        },
        "branch": {
            "type": "string",
            "description": "Git branch name. Default: 'main'",
            "nullable": True,
        },
        "confirm": {
            "type": "boolean",
            "description": "Required confirmation for destructive actions like trigger_build",
            "nullable": True,
        },
    }
    output_type = "string"

    WORKFLOW_PATH = os.environ.get(
        "WORKFLOW_PATH", "/opt/smartclass/.github/workflows/ci-cd.yml"
    )

    # Actions that require confirmation
    DESTRUCTIVE_ACTIONS = {"trigger_build", "deploy", "restart_production"}

    def forward(self, action: str, branch: str = "main", confirm: bool = False) -> str:
        action = action.strip().lower()
        branch = branch or "main"

        # Check if action requires confirmation
        if action in self.DESTRUCTIVE_ACTIONS and not confirm:
            result = f"⚠️ Action '{action}' requires confirmation. This action can affect production systems.\n\nTo proceed, call again with confirm=True.\n\nExample: cicd_pipeline(action='{action}', branch='{branch}', confirm=True)"
        elif action == "status":
            result = self._pipeline_status(branch)
        elif action == "config":
            result = self._show_config()
        elif action == "images":
            result = self._list_images()
        elif action == "trigger_info":
            result = self._trigger_info()
        elif action == "trigger_build":
            result = self._trigger_build(branch, confirmed=True)
        else:
            result = f"❌ Unknown action '{action}'. Use: status, config, images, trigger_info, trigger_build"

        return result

    def _pipeline_status(self, branch: str) -> str:
        try:
            result = subprocess.run(
                ["gh", "run", "list", "--branch", branch, "--limit", "5"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode == 0:
                return f"🔄 **Recent Pipeline Runs** (branch: {branch}):\n\n```\n{result.stdout}\n```"
            else:
                return f"⚠️ Could not fetch pipeline status (gh CLI error).\n\nCheck manually: `gh run list --branch {branch}`"
        except FileNotFoundError:
            return f"""⚠️ GitHub CLI (`gh`) not available.

**Check pipeline status manually:**
- GitHub Actions: `https://github.com/<owner>/smart-attendance/actions`
- Branch: `{branch}`
- Or install `gh`: `curl -sS https://webi.sh/gh | sh`"""

    def _show_config(self) -> str:
        if os.path.exists(self.WORKFLOW_PATH):
            with open(self.WORKFLOW_PATH) as f:
                content = f.read()
            return f"📋 **CI/CD Workflow** (`{self.WORKFLOW_PATH}`):\n\n```yaml\n{content[:3000]}\n```"
        else:
            return """📋 **CI/CD Pipeline Configuration**:

```
Triggers:
  - Pull requests to any branch
  - Pushes to main/master
  - Version tags (v*)
  - Manual workflow dispatch

Stages:
  1. Python CI: pytest, import checks
  2. Frontend CI: lint, build
  3. Docker Images: build + push to GHCR

Images Published:
  - ghcr.io/<owner>/smart-attendance-edge
  - ghcr.io/<owner>/smart-attendance-api
  - ghcr.io/<owner>/smart-attendance-frontend

Tags: branch, PR number, semver, commit sha, latest
```"""

    def _list_images(self) -> str:
        try:
            result = subprocess.run(
                [
                    "docker",
                    "images",
                    "--filter",
                    "reference=*smartclass*",
                    "--format",
                    "table {{.Repository}}\t{{.Tag}}\t{{.Size}}\t{{.CreatedAt}}",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.stdout.strip():
                return f"🐳 **Local Docker Images**:\n\n```\n{result.stdout}\n```"
            else:
                return "Info: No local SmartClass images found. Check GHCR registry."
        except Exception:
            return "⚠️ Cannot list images. Docker may not be available."

    def _trigger_info(self) -> str:
        return """🚀 **CI/CD Trigger Methods**:

**Automatic Triggers:**
- Push to `main` or `master` → full pipeline
- Pull request → test + lint (no image push)
- Tag `v*` → build + push versioned images

**Manual Trigger:**
```bash
# Via GitHub CLI
gh workflow run ci-cd.yml --ref main

# Via GitHub UI
Actions → CI/CD → Run workflow → Select branch
```

**Local Build (for testing):**
```bash
# Build all images locally
docker compose build

# Build specific service
docker compose build api
docker compose build edge
docker compose build frontend
```"""

    def _trigger_build(self, branch: str, confirmed: bool = False) -> str:
        """Trigger a new CI/CD build (requires confirmation)."""
        if not confirmed:
            return "❌ Build trigger requires explicit confirmation"

        try:
            # Trigger workflow dispatch
            result = subprocess.run(
                ["gh", "workflow", "run", "ci-cd.yml", "--ref", branch],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode == 0:
                return f"✅ **Build Triggered** for branch '{branch}'\n\nMonitor progress: `gh run list --branch {branch}`"
            else:
                return f"❌ Failed to trigger build: {result.stderr}"
        except subprocess.TimeoutExpired:
            return "⚠️ Build trigger timed out"
        except FileNotFoundError:
            return "❌ GitHub CLI (gh) not found. Install: https://cli.github.com/"
        except Exception as e:
            return f"❌ Error triggering build: {e!s}"
