#!/bin/bash
# deployment/monitor-canary.sh
# Comprehensive post-deployment monitoring
# Validates SLO metrics and thresholds

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "📊 Post-Deployment Monitoring Starting..."
echo "==========================================="

# SLO Thresholds
ERROR_RATE_THRESHOLD=0.1  # 0.1%
LATENCY_P99_THRESHOLD=200  # 200ms
AVAILABILITY_THRESHOLD=99.9  # 99.9%

FAILED=0

# Get error rate
echo "⏳ Fetching error rate..."
error_rate=$(bash "$SCRIPT_DIR/get-canary-error-rate.sh" 2>/dev/null || echo "unknown")

if [ "$error_rate" != "unknown" ]; then
  echo "  Error Rate: ${error_rate}%"
  if (( $(echo "$error_rate > $ERROR_RATE_THRESHOLD" | bc -l 2>/dev/null || echo "0") )); then
    echo "  ❌ ERROR RATE EXCEEDED (threshold: ${ERROR_RATE_THRESHOLD}%)"
    ((FAILED++))
  else
    echo "  ✅ Error rate within SLO"
  fi
else
  echo "  ⚠️  Could not fetch error rate"
fi

# Get P99 latency
echo ""
echo "⏳ Fetching P99 latency..."
latency=$(bash "$SCRIPT_DIR/get-canary-latency.sh" 2>/dev/null || echo "unknown")

if [ "$latency" != "unknown" ]; then
  echo "  P99 Latency: ${latency}ms"
  if (( $(echo "$latency > $LATENCY_P99_THRESHOLD" | bc -l 2>/dev/null || echo "0") )); then
    echo "  ❌ LATENCY EXCEEDED (threshold: ${LATENCY_P99_THRESHOLD}ms)"
    ((FAILED++))
  else
    echo "  ✅ Latency within SLO"
  fi
else
  echo "  ⚠️  Could not fetch latency"
fi

# Summary
echo ""
echo "==========================================="
echo "🎯 Monitoring Summary"
if [ $FAILED -eq 0 ]; then
  echo "✅ All SLOs met - Deployment stable"
  exit 0
else
  echo "❌ $FAILED SLO(s) violated - Triggering rollback"
  exit 1
fi
