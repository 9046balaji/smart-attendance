#!/bin/bash
# Canary deployment monitoring

set -euo pipefail

MONITORING_DURATION=${1:-300}  # seconds
DATADOG_API_KEY="${DATADOG_API_KEY:-}"
ALERT_THRESHOLD_ERROR_RATE=1.0
ALERT_THRESHOLD_LATENCY=200  # ms

echo "Monitoring canary deployment for ${MONITORING_DURATION}s..."
echo "============================================================"

# Monitor metrics every 30 seconds
INTERVAL=30
ELAPSED=0

while [ $ELAPSED -lt $MONITORING_DURATION ]; do
    echo "[$ELAPSED/$MONITORING_DURATION] Checking metrics..."
    
    # Query error rate from Datadog/Prometheus
    if [ -n "$DATADOG_API_KEY" ]; then
        # Datadog query example
        ERROR_RATE=$(curl -s \
          -H "DD-API-KEY: $DATADOG_API_KEY" \
          "https://api.datadoghq.com/api/v1/query?query=avg:trace.web.request.errors{service:smartclass-eap-canary}" \
          | jq -r '.series[0].pointlist[-1][1] // 0')
        
        LATENCY=$(curl -s \
          -H "DD-API-KEY: $DATADOG_API_KEY" \
          "https://api.datadoghq.com/api/v1/query?query=avg:trace.web.request.duration{service:smartclass-eap-canary}" \
          | jq -r '.series[0].pointlist[-1][1] // 0')
    else
        # Prometheus query example
        ERROR_RATE=$(curl -s \
          'http://prometheus:9090/api/v1/query?query=rate(smartclass_errors_total{service="canary"}[5m])' \
          | jq -r '.data.result[0].value[1] // 0')
        
        LATENCY=$(curl -s \
          'http://prometheus:9090/api/v1/query?query=smartclass_request_duration_ms{service="canary"}' \
          | jq -r '.data.result[0].value[1] // 0')
    fi
    
    echo "  Error Rate: ${ERROR_RATE}%"
    echo "  Latency: ${LATENCY}ms"
    
    # Check thresholds
    if (( $(echo "$ERROR_RATE > $ALERT_THRESHOLD_ERROR_RATE" | bc -l) )); then
        echo "❌ ERROR RATE TOO HIGH! ($ERROR_RATE% > $ALERT_THRESHOLD_ERROR_RATE%)"
        exit 1
    fi
    
    if (( $(echo "$LATENCY > $ALERT_THRESHOLD_LATENCY" | bc -l) )); then
        echo "⚠️  LATENCY WARNING! ($LATENCY ms > $ALERT_THRESHOLD_LATENCY ms)"
    fi
    
    ELAPSED=$((ELAPSED + INTERVAL))
    
    if [ $ELAPSED -lt $MONITORING_DURATION ]; then
        sleep $INTERVAL
    fi
done

echo ""
echo "============================================================"
echo "✓ Canary monitoring complete. Metrics within threshold."
echo "============================================================"
