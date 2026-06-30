import os
import subprocess

from smolagents import Tool


class DatabaseMigrationTool(Tool):
    name = "database_migration"
    description = """Manage PostgreSQL database migrations using Alembic.
Commands: current (show current revision), history (show migration history),
upgrade (apply migrations), downgrade (rollback), heads (show latest available).
Use for applying schema changes, checking migration status, or rolling back."""
    inputs = {
        "command": {
            "type": "string",
            "description": "Alembic command. One of: current, history, upgrade, downgrade, heads, branches",
        },
        "revision": {
            "type": "string",
            "description": "Target revision for upgrade/downgrade. Use 'head' for latest, '-1' for one step back, or specific revision hash.",
            "nullable": True,
        },
        "message": {
            "type": "string",
            "description": "Message for creating new migration (only with 'revision' command).",
            "nullable": True,
        },
    }
    output_type = "string"

    ALLOWED_COMMANDS = {
        "current",
        "history",
        "upgrade",
        "downgrade",
        "heads",
        "branches",
        "revision",
    }
    ALEMBIC_DIR = os.environ.get("ALEMBIC_DIR", "/opt/smartclass/services/api")

    def forward(self, command: str, revision: str = "head", message: str = "") -> str:
        command = command.strip().lower()
        if command not in self.ALLOWED_COMMANDS:
            return f"❌ Invalid command '{command}'. Allowed: {', '.join(sorted(self.ALLOWED_COMMANDS))}"

        cmd = ["alembic", command]

        if command in ("upgrade", "downgrade"):
            cmd.append(revision or "head")
        elif command == "revision":
            if message:
                cmd.extend(["--autogenerate", "-m", message])
            else:
                return (
                    "❌ 'revision' command requires a message describing the migration."
                )

        print(f"[database_migration] Running: {' '.join(cmd)} in {self.ALEMBIC_DIR}")

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=self.ALEMBIC_DIR,
                timeout=60,
            )
            output = result.stdout + result.stderr
            status = "✅" if result.returncode == 0 else "❌"
            print(f"[database_migration] Return code: {result.returncode}")
            return f"{status} `alembic {command}` (rc={result.returncode})\n\n{output}"
        except FileNotFoundError:
            return "❌ Alembic not found. Is it installed? (`pip install alembic`)"
        except Exception as e:
            return f"❌ Error: {e!s}"
