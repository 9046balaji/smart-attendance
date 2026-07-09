import os
import subprocess
import sys


def main():
    worker_mode = os.environ.get("WORKER_MODE", "false").lower() == "true"

    if worker_mode:
        print("Starting in WORKER mode (redis_consumer)...", flush=True)
        # Note: assuming python is in PATH or we use the current executable
        os.execv(sys.executable, [sys.executable, "-m", "app.workers.redis_consumer"])
    else:
        print("Starting in API mode (FastAPI)...", flush=True)
        print("Running database migrations...", flush=True)
        # Using python -m to run alembic
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
        
        print("Starting Uvicorn server...", flush=True)
        os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"])

if __name__ == "__main__":
    main()
