import os
import subprocess
import sys


def main():
    # If custom command args passed directly to entrypoint
    if len(sys.argv) > 1:
        cmd = sys.argv[1:]
        # If first arg is python / python3, invoke with sys.executable
        if cmd[0] in ("python", "python3"):
            os.execv(sys.executable, [sys.executable] + cmd[1:])
        else:
            os.execvp(cmd[0], cmd)
        return

    worker_mode = os.environ.get("WORKER_MODE", "false").lower() in ("true", "1", "yes")

    if worker_mode:
        print("Starting in WORKER mode (redis_consumer)...", flush=True)
        os.execv(sys.executable, [sys.executable, "-m", "app.workers.redis_consumer"])
    else:
        print("Starting in API mode (FastAPI)...", flush=True)
        # Attempt alembic migrations, log error if fails but allow override/resilience
        auto_migrate = os.environ.get("RUN_MIGRATIONS", "true").lower() in ("true", "1", "yes")
        if auto_migrate:
            print("Running database migrations...", flush=True)
            try:
                subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
            except Exception as e:
                print(f"Warning: Alembic migration encountered an issue: {e}", flush=True)
        
        host = os.environ.get("HOST", "0.0.0.0")
        port = os.environ.get("PORT", "8000")
        workers = os.environ.get("WORKERS", "4")
        print(f"Starting Uvicorn server on {host}:{port} with {workers} workers...", flush=True)
        os.execv(
            sys.executable,
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                host,
                "--port",
                str(port),
                "--workers",
                str(workers),
            ],
        )


if __name__ == "__main__":
    main()
