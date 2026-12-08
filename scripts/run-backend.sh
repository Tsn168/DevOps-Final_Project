#!/usr/bin/env bash
# Start all 5 backend services locally (SQLite, no Docker). Ctrl-C stops them all.
# Needs only `uv`; it fetches Python 3.12 and each service's deps into its cache.
set -euo pipefail
ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel 2>/dev/null || pwd)"
SVC="$ROOT/backend/services"

run() { # name port [ENV=val ...]
  local name=$1 port=$2; shift 2
  ( cd "$SVC/$name" && env "$@" uv run --quiet --no-project --python 3.12 \
      --with-requirements requirements-dev.txt \
      uvicorn app.main:app --port "$port" 2>&1 | sed -u "s/^/[$name] /" ) &
}

trap 'kill 0' EXIT
run marketdata   8001 MARKETDATA_DATABASE_URL=sqlite+aiosqlite:///./marketdata.db
run portfolio    8004 PORTFOLIO_MARKET_DATA_URL=http://localhost:8001
run trading      8003 TRADING_MARKET_DATA_URL=http://localhost:8001 TRADING_PORTFOLIO_URL=http://localhost:8004
run strategy     8002 STRATEGY_MARKET_DATA_URL=http://localhost:8001 STRATEGY_TRADING_URL=http://localhost:8003
run notification 8005 NOTIFICATION_PORTFOLIO_URL=http://localhost:8004
wait
