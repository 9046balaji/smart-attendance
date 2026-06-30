#!/bin/bash
# services/api/docker-entrypoint.sh
# Safely handles conditional logic: API mode vs Worker mode
# Usage: ENTRYPOINT ["./docker-entrypoint.sh"]

set -e

# Migrations run before service startup
if [ "$WORKER_MODE" = "true" ]; then
    echo "Starting in WORKER mode (redis_consumer)..."
    exec python -m app.redis_consumer
else
    echo "Starting in API mode (FastAPI)..."
    echo "Running database migrations..."
    alembic upgrade head
    
    echo "Starting Uvicorn server..."
    exec uvicorn app.main:app \
        --host 0.0.0.0 \
        --port 8000 \
        --workers 4
fi
