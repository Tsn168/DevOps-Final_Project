# Market Data Service

Fetches public Binance prices and OHLCV data for the dashboard and other services. It uses no exchange credentials.

## Run locally

```bash
cd backend/services/marketdata
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export MARKETDATA_DATABASE_URL=sqlite+aiosqlite:///./marketdata.db
uvicorn app.main:app --reload
```

By default the service connects to `marketdata-db` using PostgreSQL. Override `MARKETDATA_DATABASE_URL` for local development. The tracked pairs, polling interval, request timeout, and retry count can be configured with `MARKETDATA_SYMBOLS`, `MARKETDATA_POLL_INTERVAL_SECONDS`, `MARKETDATA_REQUEST_TIMEOUT_SECONDS`, and `MARKETDATA_RETRIES`.

The application creates missing tables on startup. The initial Alembic migration is also provided for environments that manage schema changes explicitly:

```bash
alembic upgrade head
```

## API

- `GET /symbols` — configured pairs
- `GET /prices/{symbol}` — latest price with ISO timestamp and `cached` status
- `GET /candles/{symbol}?interval=1m&limit=100` — OHLCV records, oldest first
- `GET /health` — database readiness
- `GET /metrics` — Prometheus metrics, including exchange fetch failures and latency

Exchange calls use a timeout and bounded exponential retries. If an exchange request fails, previously stored prices and candles remain available. If no cached data exists, the affected request returns `503` rather than presenting missing data as a successful response.

## Checks

```bash
pytest
ruff check . && ruff format --check .
```
