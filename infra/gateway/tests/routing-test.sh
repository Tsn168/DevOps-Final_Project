#!/usr/bin/env bash
# Routing tests for the API gateway (README A6). Run against a running stack:
#   GATEWAY_URL=http://localhost:8080 infra/gateway/tests/routing-test.sh
# SERVICES limits the checked services while some are not deployed yet:
#   SERVICES="strategy trading notification" infra/gateway/tests/routing-test.sh
set -uo pipefail

GATEWAY_URL="${GATEWAY_URL:-http://localhost:8080}"
SERVICES="${SERVICES:-market strategy trading portfolio notification}"
failures=0

pass() { echo "PASS  $1"; }
fail() { echo "FAIL  $1"; failures=$((failures + 1)); }

# check <description> <expected status> <path> [extra curl args...]
check() {
    local desc="$1" expected="$2" path="$3"
    shift 3
    local status
    status=$(curl -s -o /dev/null -w '%{http_code}' "$@" "$GATEWAY_URL$path")
    if [[ "$status" == "$expected" ]]; then pass "$desc ($status)"; else fail "$desc: expected $expected, got $status"; fi
}

# header <description> <path> <header name>
header() {
    local desc="$1" path="$2" name="$3"
    # Headers into a variable first: `curl | grep -q` under pipefail fails at random
    # when grep exits early and curl gets SIGPIPE.
    local headers
    headers=$(curl -s -D - -o /dev/null "$GATEWAY_URL$path")
    if grep -qi "^$name:" <<< "$headers"; then pass "$desc"; else fail "$desc: no $name header"; fi
}

echo "Gateway: $GATEWAY_URL"

check "gateway health" 200 /healthz
check "frontend served at /" 200 /

for svc in $SERVICES; do
    check "$svc health via /api/$svc/health" 200 "/api/$svc/health"
done

check "unknown API route returns 404" 404 /api/does-not-exist/health

first="${SERVICES%% *}"
header "X-Request-ID generated" "/api/$first/health" X-Request-ID
header "X-Content-Type-Options set on API" "/api/$first/health" X-Content-Type-Options
header "X-Frame-Options set on API" "/api/$first/health" X-Frame-Options

sent="routing-test-$$"
got=$(curl -s -D - -o /dev/null -H "X-Request-ID: $sent" "$GATEWAY_URL/api/$first/health" \
    | grep -i '^X-Request-ID:' | tr -d '\r' | awk '{print $2}')
if [[ "$got" == "$sent" ]]; then pass "caller's X-Request-ID kept"; else fail "caller's X-Request-ID kept: got '$got'"; fi

if grep -qi '^Server: nginx/' <<< "$(curl -s -D - -o /dev/null "$GATEWAY_URL/healthz")"; then
    fail "nginx version hidden"
else
    pass "nginx version hidden"
fi

echo
if (( failures > 0 )); then echo "$failures check(s) failed"; exit 1; fi
echo "All checks passed"
