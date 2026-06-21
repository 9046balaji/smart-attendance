#!/bin/bash
# deployment/get-canary-latency.sh
# Query P99 latency from monitoring stack (Prometheus)
# Returns latency in milliseconds

set -euo pipefail

PROMETHEUS_URL="${PROMETHEUS_URL:-http://localhost:9090}"
TIMEOUT=10

echo "⏱️  Querying canary P99 latency from Prometheus..." >&2

# Query Prometheus for P99 latency in last 5 minutes
query='histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[5m])) * 1000'

# URL encode the query
encoded_query=$(echo -n "$query" | jq -sRr @uri)

# Query Prometheus instant API
if response=$(curl -s --max-time "$TIMEOUT" \
  "${PROMETHEUS_URL}/api/v1/query?query=${encoded_query}" 2>/dev/null); then
  
  # Extract the latency value
  latency=$(echo "$response" | jq -r '.data.result[0].value[1]' 2>/dev/null || echo "0")
  
  # Round to integer
  latency=$(printf "%.0f" "$latency" 2>/dev/null || echo "0")
  
  echo "$latency"
  exit 0
else
  echo "Error: Failed to query Prometheus" >&2
  echo "0"
  exit 1
fi
