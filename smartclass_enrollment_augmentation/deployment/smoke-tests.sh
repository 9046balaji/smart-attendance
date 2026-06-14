#!/bin/bash
# Smoke tests - Quick validation after deployment

set -euo pipefail

BASE_URL="${1:-http://localhost:8001}"
TIMEOUT=300
START_TIME=$(date +%s)

echo "Running smoke tests against $BASE_URL..."
echo "========================================"

# Colors
GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m'

pass_test() {
    echo -e "${GREEN}✓${NC} $1"
}

fail_test() {
    echo -e "${RED}✗${NC} $1"
    exit 1
}

# Test 1: Monitoring dashboard health
echo -n "Testing monitoring dashboard health... "
if curl -sf "$BASE_URL/health" > /dev/null 2>&1; then
    pass_test "Monitoring dashboard is healthy"
else
    fail_test "Monitoring dashboard health check failed"
fi

# Test 2: Hub DB connectivity
echo -n "Testing Hub DB connectivity... "
if curl -sf "$BASE_URL/api/health/database" > /dev/null 2>&1; then
    pass_test "Hub DB is accessible"
else
    fail_test "Hub DB connectivity failed"
fi

# Test 3: Edge API availability
echo -n "Testing Edge API availability... "
if curl -sf "http://localhost:8000/api/v1/status" > /dev/null 2>&1; then
    pass_test "Edge API is available"
else
    fail_test "Edge API is not responding"
fi

# Test 4: Model cache availability
echo -n "Testing Model cache availability... "
if curl -sf "http://localhost:7000/health" > /dev/null 2>&1; then
    pass_test "Model cache is available"
else
    fail_test "Model cache is not responding"
fi

# Test 5: Check for errors in recent logs
echo -n "Checking for errors in logs... "
ERROR_COUNT=$(curl -sf "$BASE_URL/api/logs/errors?timeframe=5m" 2>/dev/null | jq '.count // 0')
if [ "$ERROR_COUNT" -lt 5 ]; then
    pass_test "Error count acceptable ($ERROR_COUNT)"
else
    fail_test "Too many errors in logs ($ERROR_COUNT)"
fi

# Test 6: Enrollment service status
echo -n "Checking enrollment service status... "
if curl -sf "$BASE_URL/api/enrollment/status" > /dev/null 2>&1; then
    pass_test "Enrollment service is responding"
else
    fail_test "Enrollment service not responding"
fi

# Test 7: Database migration status
echo -n "Verifying database migrations... "
MIGRATION_STATUS=$(curl -sf "$BASE_URL/api/health/database" 2>/dev/null | jq -r '.migrations_applied // false')
if [ "$MIGRATION_STATUS" = "true" ]; then
    pass_test "Database migrations applied"
else
    fail_test "Database migrations not applied"
fi

# Test 8: API response time
echo -n "Testing API response time... "
RESPONSE_TIME=$(curl -w '%{time_total}' -o /dev/null -s "$BASE_URL/api/health")
RESPONSE_TIME_MS=$(echo "$RESPONSE_TIME * 1000" | bc | cut -d. -f1)
if [ "$RESPONSE_TIME_MS" -lt 500 ]; then
    pass_test "API response time acceptable ($RESPONSE_TIME_MS ms)"
else
    fail_test "API response time too high ($RESPONSE_TIME_MS ms)"
fi

echo ""
echo "========================================"
echo "All smoke tests passed! ✓"
echo "========================================"
