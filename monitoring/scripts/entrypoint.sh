#!/bin/sh
# monitoring/scripts/entrypoint.sh
# Safely handles conditional exporter type selection
# Usage: ENTRYPOINT ["/entrypoint.sh"]

set -e

if [ -z "$EXPORTER_TYPE" ]; then
    echo "Error: EXPORTER_TYPE environment variable not set"
    echo "Must be one of: redis, postgres"
    exit 1
fi

case "$EXPORTER_TYPE" in
    redis)
        echo "Starting Redis Exporter..."
        exec redis_exporter \
            --redis.addr="${REDIS_ADDR:-redis://redis:6379}" \
            ${REDIS_PASSWORD:+--redis.password="$REDIS_PASSWORD"}
        ;;
    postgres)
        echo "Starting PostgreSQL Exporter..."
        if [ -z "$DATA_SOURCE_NAME" ]; then
            echo "Error: DATA_SOURCE_NAME required for PostgreSQL exporter"
            exit 1
        fi
        exec postgres_exporter
        ;;
    *)
        echo "Error: Unknown EXPORTER_TYPE: $EXPORTER_TYPE"
        echo "Must be one of: redis, postgres"
        exit 1
        ;;
esac
