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

By default the service connects to `marketdata-db` using PostgreSQL. Override `MARKETDATA_DATABASE_URL` for local development. Configuration is read from environment variables and a `.env` file in this directory. The tracked pairs, Binance API base URL, polling interval, request timeout, and retry count can be configured with `MARKETDATA_SYMBOLS`, `MARKETDATA_BINANCE_API_URL`, `MARKETDATA_POLL_INTERVAL_SECONDS`, `MARKETDATA_REQUEST_TIMEOUT_SECONDS`, and `MARKETDATA_RETRIES`. The Binance API URL is a base URL ending in `/api/v3`; CCXT constructs the ticker and candle endpoints.

Copy `.env.example` to `.env` to use the Binance data API endpoint. `.env` is ignored by Git; commit only the example template, never local environment values.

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

`{symbol}` on both `/prices` and `/candles` accepts a configured pair in either spelling: `BTC/USDT` (as returned by `GET /symbols`) or `BTCUSDT` (no slash, as the Trading and Portfolio clients send it). Matching is case-insensitive, so `btcusdt` works too. The response's `symbol` field always uses the configured display form (`BTC/USDT`), whichever spelling the request used, so consumers can key their maps on it. An unconfigured pair returns `404 {"detail":"Symbol is not configured"}`; a pair matching two configured entries that differ only by case or separator is treated the same way.

```text
GET /prices/BTCUSDT      -> 200 {"symbol":"BTC/USDT", "price":"65000.000000000000", ...}
GET /prices/BTC%2FUSDT   -> 200 {"symbol":"BTC/USDT", ...}
GET /prices/DOGE/USDT    -> 404 {"detail":"Symbol is not configured"}
```

Exchange calls use a timeout and bounded exponential retries. If an exchange request fails, previously stored prices and candles remain available. If no cached data exists, the affected request returns `503` rather than presenting missing data as a successful response.

## Checks

```bash
pytest
ruff check . && ruff format --check .
```
