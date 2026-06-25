import os

from smolagents import Tool


class EnvironmentConfigTool(Tool):
    name = "environment_config"
    description = """Manage environment configuration for the SmartClass system.
Can validate .env files, show current config (redacted), check for missing variables,
or generate .env templates for different environments (development, production, edge).
Never exposes secret values — only validates their presence."""
    inputs = {
        "action": {
            "type": "string",
            "description": "One of: validate (check .env), template (generate .env.example), show (display redacted config), check_missing (find missing required vars)",
        },
        "environment": {
            "type": "string",
            "description": "Target environment: development, production, edge. Default: development",
            "nullable": True,
        },
        "env_file_path": {
            "type": "string",
            "description": "Path to .env file. Default: /opt/smartclass/.env",
            "nullable": True,
        },
    }
    output_type = "string"

    REQUIRED_VARS = {
        "development": {
            "central": [
                "DATABASE_URL",
                "REDIS_URL",
                "JWT_SECRET_KEY",
                "CORS_ORIGINS",
                "ENVIRONMENT",
            ],
            "edge": ["REDIS_URL", "EDGE_CONFIG_PATH", "PYTHONPATH"],
            "frontend": ["VITE_API_URL"],
        },
        "production": {
            "central": [
                "DATABASE_URL",
                "REDIS_URL",
                "JWT_SECRET_KEY",
                "CORS_ORIGINS",
                "ENVIRONMENT",
                "REDIS_PASSWORD",
            ],
            "edge": ["REDIS_URL", "REDIS_PASSWORD", "EDGE_CONFIG_PATH", "PYTHONPATH"],
            "frontend": ["VITE_API_URL"],
        },
    }

    TEMPLATES = {
        "development": """# SmartClass Development Environment
# ===================================

# Central Server
DATABASE_URL=postgresql+asyncpg://sc_user:<DEV_PASSWORD>@postgres:5432/smartclass
REDIS_URL=redis://redis:6379
REDIS_PASSWORD=
JWT_SECRET_KEY=<generate-256-bit-secret-here>
CORS_ORIGINS=["http://localhost:5173"]
ENVIRONMENT=development

# Edge Node
EDGE_CONFIG_PATH=/opt/smartclass/config/edge_config.yaml
PYTHONPATH=/opt/smartclass/src

# Frontend (build arg)
VITE_API_URL=http://localhost:8000
""",
        "production": """# SmartClass Production Environment
# ===================================

# Central Server
DATABASE_URL=postgresql+asyncpg://sc_user:<SECURE_PASSWORD>@<DB_HOST>:5432/smartclass
REDIS_URL=redis://:<REDIS_PASSWORD>@<REDIS_HOST>:6379
REDIS_PASSWORD=<SECURE_REDIS_PASSWORD>
JWT_SECRET_KEY=<GENERATE_256_BIT_SECRET>
CORS_ORIGINS=["https://smartclass.yourdomain.com"]
ENVIRONMENT=production

# Edge Node
EDGE_CONFIG_PATH=/opt/smartclass/config/edge_config.yaml
PYTHONPATH=/opt/smartclass/src

# Frontend (build arg)
VITE_API_URL=https://api.smartclass.yourdomain.com
""",
        "edge": """# SmartClass Edge Node Environment
# ==================================

REDIS_URL=redis://<CENTRAL_SERVER_IP>:6379
REDIS_PASSWORD=<REDIS_PASSWORD_IF_SET>
EDGE_CONFIG_PATH=/opt/smartclass/config/edge_config.yaml
PYTHONPATH=/opt/smartclass/src
EDGE_NODE_ID=<UNIQUE_NODE_ID>
SECTION_KEY=<SECTION_KEY>
""",
    }

    def forward(
        self, action: str, environment: str = "development", env_file_path: str = ""
    ) -> str:
        action = action.strip().lower()
        environment = (environment or "development").strip().lower()
        env_file_path = env_file_path or "/opt/smartclass/.env"

        if action == "template":
            template = self.TEMPLATES.get(environment, self.TEMPLATES["development"])
            return (
                f"📄 `.env` template for **{environment}**:\n\n```env\n{template}\n```"
            )

        elif action in {"validate", "check_missing"}:
            return self._validate_env(env_file_path, environment)

        elif action == "show":
            return self._show_redacted(env_file_path)

        else:
            return f"❌ Unknown action '{action}'. Use: validate, template, show, check_missing"

    def _validate_env(self, path: str, environment: str) -> str:
        if not os.path.exists(path):
            return f"❌ File not found: {path}\n\nUse `template` action to generate a .env.example"

        with open(path) as f:
            lines = f.readlines()

        defined_vars = set()
        for line in lines:
            cleaned_line = line.strip()
            if (
                cleaned_line
                and not cleaned_line.startswith("#")
                and "=" in cleaned_line
            ):
                var_name = cleaned_line.split("=", 1)[0].strip()
                defined_vars.add(var_name)

        required = self.REQUIRED_VARS.get(
            environment, self.REQUIRED_VARS["development"]
        )
        all_required = set()
        for vars_list in required.values():
            all_required.update(vars_list)

        missing = all_required - defined_vars
        extra = defined_vars - all_required

        lines_out = [f"🔍 **Environment Validation** ({environment})\n"]
        lines_out.append(f"File: `{path}`\n")

        if not missing:
            lines_out.append("✅ All required variables are defined\n")
        else:
            lines_out.append("❌ **Missing variables:**")
            for var in sorted(missing):
                lines_out.append(f"  - `{var}`")
            lines_out.append("")

        if extra:
            lines_out.append(
                "Info: **Additional variables (not required but present):**"
            )
            for var in sorted(extra):
                lines_out.append(f"  - `{var}`")

        # Check JWT secret strength
        for line in open(path):
            if line.startswith("JWT_SECRET_KEY="):
                value = line.split("=", 1)[1].strip()
                if len(value) < 32:
                    lines_out.append(
                        "\n⚠️ JWT_SECRET_KEY appears too short (< 256 bits). Use `openssl rand -hex 32` to generate."
                    )

        return "\n".join(lines_out)

    def _show_redacted(self, path: str) -> str:
        if not os.path.exists(path):
            return f"❌ File not found: {path}"

        lines_out = [f"📋 **Current Config** (redacted) — `{path}`\n"]
        sensitive_keywords = {"password", "secret", "key", "token"}

        with open(path) as f:
            for line in f:
                cleaned_line = line.strip()
                if not cleaned_line or cleaned_line.startswith("#"):
                    continue
                if "=" in line:
                    var, value = line.split("=", 1)
                    var = var.strip()
                    if any(kw in var.lower() for kw in sensitive_keywords):
                        lines_out.append(f"  `{var}` = ******* (redacted)")
                    else:
                        lines_out.append(f"  `{var}` = {value.strip()}")

        return "\n".join(lines_out)
