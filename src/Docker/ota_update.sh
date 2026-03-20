#!/usr/bin/env bash
set -Eeuo pipefail

LOG_FILE="/var/log/smartclass_ota.log"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="${SCRIPT_DIR}/docker-compose.yml"
SERVICE_NAME="smartclass-edge"
HEALTH_URL="http://localhost:9100/metrics"

REGISTRY_URL="${REGISTRY_URL:?REGISTRY_URL is required}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
TARGET_IMAGE="${REGISTRY_URL}:${IMAGE_TAG}"
PREVIOUS_TAG="${PREVIOUS_TAG:-}"

REDIS_HOST="${REDIS_HOST:-192.168.30.10}"
REDIS_PORT="${REDIS_PORT:-6379}"
REDIS_PASSWORD="${REDIS_PASSWORD:-}"

log() {
  local msg="$1"
  local ts
  ts="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
  echo "${ts} ${msg}" | tee -a "$LOG_FILE"
}

redis_emit() {
  local result="$1"
  local detail="$2"
  if ! command -v redis-cli >/dev/null 2>&1; then
    log "redis-cli not found; skipping ota_events publish"
    return 0
  fi

  local -a redis_cmd=(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT")
  if [[ -n "$REDIS_PASSWORD" ]]; then
    redis_cmd+=( -a "$REDIS_PASSWORD" )
  fi

  "${redis_cmd[@]}" XADD ota_events '*' \
    ts "$(date -u +"%Y-%m-%dT%H:%M:%SZ")" \
    node "$(hostname)" \
    image "$TARGET_IMAGE" \
    result "$result" \
    detail "$detail" >/dev/null 2>&1 || true
}

get_running_container_id() {
  docker compose -f "$COMPOSE_FILE" ps -q "$SERVICE_NAME" 2>/dev/null || true
}

get_current_running_digest() {
  local cid
  cid="$(get_running_container_id)"
  if [[ -z "$cid" ]]; then
    echo ""
    return 0
  fi
  docker inspect --format '{{index .Image}}' "$cid" 2>/dev/null || echo ""
}

get_remote_digest() {
  docker manifest inspect "$TARGET_IMAGE" 2>/dev/null | sed -n 's/.*"digest"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n1
}

get_previous_image() {
  if [[ -n "$PREVIOUS_TAG" ]]; then
    echo "${REGISTRY_URL}:${PREVIOUS_TAG}"
    return 0
  fi

  local cid
  cid="$(get_running_container_id)"
  if [[ -z "$cid" ]]; then
    echo ""
    return 0
  fi

  docker inspect --format '{{.Config.Image}}' "$cid" 2>/dev/null || echo ""
}

rollback() {
  local previous_image
  previous_image="$(get_previous_image)"

  if [[ -z "$previous_image" ]]; then
    log "rollback failed: PREVIOUS_TAG/current image unavailable"
    redis_emit "rollback_failed" "previous image unavailable"
    return 1
  fi

  log "rolling back to ${previous_image}"
  IMAGE_TAG="${previous_image##*:}"
  export IMAGE_TAG

  docker compose -f "$COMPOSE_FILE" down --timeout 10
  docker compose -f "$COMPOSE_FILE" up -d

  sleep 30
  if [[ "$(curl -s -o /dev/null -w "%{http_code}" "$HEALTH_URL")" == "200" ]]; then
    log "rollback succeeded"
    redis_emit "rolled_back" "health restored"
    return 0
  fi

  log "rollback health check failed"
  redis_emit "rollback_failed" "health check failed after rollback"
  return 1
}

main() {
  touch "$LOG_FILE"

  if [[ ! -f "$COMPOSE_FILE" ]]; then
    log "compose file not found: $COMPOSE_FILE"
    redis_emit "failed" "compose file missing"
    exit 1
  fi

  log "ota started target=${TARGET_IMAGE}"

  local current_digest remote_digest
  current_digest="$(get_current_running_digest)"
  remote_digest="$(get_remote_digest)"

  if [[ -n "$current_digest" && -n "$remote_digest" && "$current_digest" == *"$remote_digest"* ]]; then
    log "no update needed (digest unchanged)"
    redis_emit "no_update" "digest unchanged"
    exit 0
  fi

  log "pulling image ${TARGET_IMAGE}"
  docker pull "$TARGET_IMAGE"

  log "stopping current deployment"
  docker compose -f "$COMPOSE_FILE" down --timeout 10

  log "starting updated deployment"
  docker compose -f "$COMPOSE_FILE" up -d

  sleep 30
  if [[ "$(curl -s -o /dev/null -w "%{http_code}" "$HEALTH_URL")" == "200" ]]; then
    log "update succeeded"
    redis_emit "updated" "health check passed"
    exit 0
  fi

  log "update failed health check; initiating rollback"
  if rollback; then
    exit 0
  fi

  exit 1
}

main "$@"
