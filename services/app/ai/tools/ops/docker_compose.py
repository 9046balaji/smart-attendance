import os
import subprocess

from smolagents import Tool


class DockerComposeTool(Tool):
    name = "docker_compose"
    description = """Manage the SmartClass Docker Compose stack.
Services: redis, postgres, api, api_worker, edge, frontend, prometheus.
Actions: up (start), down (stop), restart, ps (status), logs (view logs), build (rebuild).
Use this to start/stop services, check status, view logs, or rebuild after code changes."""
    inputs = {
        "action": {
            "type": "string",
            "description": "Docker compose action. One of: up, down, restart, ps, logs, build, pull, exec",
        },
        "service": {
            "type": "string",
            "description": "Optional service name: redis, postgres, api, api_worker, edge, frontend, prometheus. Leave empty for all services.",
            "nullable": True,
        },
        "options": {
            "type": "string",
            "description": "Additional flags. Examples: '-d' for detached, '--tail=50' for logs, '--build' for up with rebuild. NOTE: Destructive flags like '-v' are not allowed.",
            "nullable": True,
        },
    }
    output_type = "string"

    ALLOWED_ACTIONS = {
        "up",
        "down",
        "restart",
        "ps",
        "logs",
        "build",
        "pull",
        "exec",
        "top",
        "config",
    }
    ALLOWED_SERVICES = {
        "redis",
        "postgres",
        "api",
        "api_worker",
        "edge",
        "frontend",
        "prometheus",
        "",
    }
    PROJECT_DIR = os.environ.get("SMARTCLASS_PROJECT_DIR", "/opt/smartclass")

    # Safety: Allowlist of safe flags per action to prevent destructive operations
    SAFE_OPTIONS = {
        "up": {
            "-d",
            "--detach",
            "--build",
            "--force-recreate",
            "--no-deps",
            "--remove-orphans",
        },
        "down": {
            "--remove-orphans"
        },  # Explicitly NO -v flag to prevent volume deletion
        "restart": set(),
        "logs": {
            "--tail",
            "--follow",
            "-f",
            "--since",
            "--until",
            "-t",
            "--timestamps",
        },
        "ps": {"-a", "--all", "--services", "--filter"},
        "build": {"--no-cache", "--pull", "--parallel"},
        "pull": {"--parallel"},
        "exec": {"-d", "--detach", "-e", "--env", "-w", "--workdir", "-u", "--user"},
        "top": set(),
        "config": {"--resolve-image-digests", "--no-interpolate", "--quiet"},
    }

    def forward(self, action: str, service: str = "", options: str = "") -> str:
        try:
            # Input validation
            action = action.strip().lower()
            if action not in self.ALLOWED_ACTIONS:
                raise ValueError(
                    f"❌ Invalid action '{action}'. Allowed: {', '.join(sorted(self.ALLOWED_ACTIONS))}"
                )

            service = (service or "").strip().lower()
            if service and service not in self.ALLOWED_SERVICES:
                raise ValueError(
                    f"❌ Unknown service '{service}'. Allowed: {', '.join(sorted(self.ALLOWED_SERVICES - {''}))}"
                )

            # Validate options against allowlist
            if options:
                option_list = options.split()
                safe_options = self.SAFE_OPTIONS.get(action, set())
                for opt in option_list:
                    # Check if option starts with any allowed option (for options with values like --tail=50)
                    if not any(
                        opt.startswith(safe_opt) or opt == safe_opt
                        for safe_opt in safe_options
                    ):
                        raise ValueError(
                            f"❌ Unsafe option '{opt}' for action '{action}'. Allowed options: {', '.join(sorted(safe_options)) if safe_options else 'none'}"
                        )

            # Build command
            cmd = ["docker", "compose"]

            # Add default flags for common actions
            if action == "up" and "-d" not in (options or ""):
                options = f"-d {options or ''}".strip()
            if action == "logs" and "--tail" not in (options or ""):
                options = f"--tail=100 {options or ''}".strip()

            cmd.append(action)

            if options:
                cmd.extend(options.split())
            if service:
                cmd.append(service)

            print(f"[docker_compose] Running: {' '.join(cmd)} in {self.PROJECT_DIR}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=self.PROJECT_DIR,
                timeout=120,
            )
            output = result.stdout + result.stderr
            status = "✅" if result.returncode == 0 else "❌"
            print(f"[docker_compose] Return code: {result.returncode}")
            return f"{status} `docker compose {action} {service} {options}` (rc={result.returncode})\n\n{output}"

        except subprocess.TimeoutExpired:
            return "⚠️ Command timed out after 120 seconds"
        except FileNotFoundError:
            return "❌ docker compose not found. Is Docker installed?"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return f"❌ Error: {e!s}"
