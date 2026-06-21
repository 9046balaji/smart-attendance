#!/bin/bash
# deployment/get-canary-error-rate.sh
# Query current error rate from monitoring stack (Prometheus)
# Returns percentage (e.g., "0.05" for 0.05%)

set -euo pipefail

PROMETHEUS_URL="${PROMETHEUS_URL:-http://localhost:9090}"
TIMEOUT=10

echo "📊 Querying canary error rate from Prometheus..." >&2

# Query Prometheus for error rate in last 5 minutes
# Formula: (errors / total) * 100
query='100 * (rate(http_requests_total{status=~"5.."}[5m]) / rate(http_requests_total[5m]))'

# URL encode the query
encoded_query=$(echo -n "$query" | jq -sRr @uri)

# Query Prometheus instant API
if response=$(curl -s --max-time "$TIMEOUT" \
  "${PROMETHEUS_URL}/api/v1/query?query=${encoded_query}" 2>/dev/null); then
  
  # Extract the error rate value
  error_rate=$(echo "$response" | jq -r '.data.result[0].value[1]' 2>/dev/null || echo "0")
  
  # Round to 2 decimal places
  error_rate=$(printf "%.2f" "$error_rate" 2>/dev/null || echo "0")
  
  echo "$error_rate"
  exit 0
else
  echo "Error: Failed to query Prometheus" >&2
  echo "0"
  exit 1
fi
