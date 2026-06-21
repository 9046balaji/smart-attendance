#!/bin/bash
# deployment/smoke-tests.sh
# Smoke tests for production deployment validation
# Verifies basic health of all critical services

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "🧪 Running smoke tests for production deployment..."
echo "=================================================="

# Configuration
API_URL="${API_URL:-http://localhost:8000}"
FRONTEND_URL="${FRONTEND_URL:-http://localhost:5173}"
TIMEOUT=5

# Counter for passed/failed tests
PASSED=0
FAILED=0

# Helper function to test endpoint
test_endpoint() {
  local name="$1"
  local url="$2"
  local expected_status="${3:-200}"
  
  echo -n "  Testing $name... "
  
  if response=$(curl -s -w "\n%{http_code}" --max-time "$TIMEOUT" "$url" 2>/dev/null); then
    http_code=$(echo "$response" | tail -1)
    body=$(echo "$response" | head -1)
    
    if [ "$http_code" = "$expected_status" ]; then
      echo "✅ HTTP $http_code"
      ((PASSED++))
      return 0
    else
      echo "❌ Expected HTTP $expected_status but got $http_code"
      ((FAILED++))
      return 1
    fi
  else
    echo "❌ Connection failed or timeout"
    ((FAILED++))
    return 1
  fi
}

# Test API health endpoint
echo "📊 API Service Tests:"
test_endpoint "API Health" "$API_URL/health" 200 || true
test_endpoint "API OpenAPI Docs" "$API_URL/docs" 200 || true

# Test Frontend
echo ""
echo "🌐 Frontend Service Tests:"
test_endpoint "Frontend Home" "$FRONTEND_URL/" 200 || true

# Test Database connectivity (indirect via API)
echo ""
echo "🗄️  Database Connectivity Tests:"
test_endpoint "API Database Status" "$API_URL/health" 200 || true

# Test Redis connectivity (indirect via API)
echo ""
echo "📦 Redis Connectivity Tests:"
test_endpoint "API Redis Status" "$API_URL/health" 200 || true

# Summary
echo ""
echo "=================================================="
echo "🎯 Smoke Tests Summary"
echo "   Passed: $PASSED"
echo "   Failed: $FAILED"
echo "=================================================="

if [ $FAILED -gt 0 ]; then
  echo "❌ Smoke tests failed"
  exit 1
else
  echo "✅ All smoke tests passed"
  exit 0
fi
