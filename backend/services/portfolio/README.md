# Portfolio Service

Owner: **Rayu**. The accounting book of the paper-trading bot: virtual balances, positions, the trade ledger and realised / unrealised PnL (root README §3.4, checklist A4).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/balance` | Cash balance — **a single object** (`{"currency","cash","updated_at"}`), because Trading reads `balance["cash"]` |
| GET | `/positions` | Open positions + mark-to-market unrealised PnL |
| POST | `/trades` | Record a filled trade (called by Trading). **Idempotent on `order_id`**: a replay returns the existing trade with `200` and records nothing |
| GET | `/trades?symbol=&limit=` | Trade ledger, newest first |
| GET | `/performance` | Equity, realised / unrealised PnL, **today's realised PnL**, win rate, trade count |
| POST | `/reset` | Back to 10,000 USDT with an empty ledger |
| GET | `/health` · `/metrics` | Health check · Prometheus metrics (incl. `atb_portfolio_equity_usd`) |

OpenAPI: `/docs` and the authoritative contract [`docs/api/portfolio.openapi.yaml`](../../../docs/api/portfolio.openapi.yaml).

All money and quantities are decimal **strings** with 8 decimal places. No `float` is used in the arithmetic.

## How the ledger works

| Action | Cash | Position | Realised PnL |
|---|---|---|---|
| `BUY qty @ price` | `-= qty * price + fee` | `qty += qty`; `avg_entry = (old_qty * old_avg + qty * price) / new_qty` | — |
| `SELL qty @ price` | `+= qty * price - fee` | `qty -= qty` | `+= (price - avg_entry) * qty - fee` |

- `equity = cash + Σ(position quantity × mark price)`.
- `win_rate` = closed SELL trades with a profit / all closed SELL trades, returned as a **percentage 0–100** rounded to 2 decimals (`62.5` means 62.5 %). `0.0` when nothing has been closed. Both consumers expect a percentage: the frontend renders `{win_rate}%` and the Notification daily summary renders `f"{win_rate:g}%"`.
- Selling more than is held is rejected with `409` and a clear `detail`; the ledger is left untouched.
- **Cash may go negative.** This service is the accounting book, not the risk engine: position sizing and balance checks live in Trading (root README §3.3), so a BUY for more than the available cash is recorded and drives `cash` negative.
- A fill whose amounts would not fit the `Numeric(24, 8)` money columns is rejected before anything is written: `422` when the request body itself is impossible (`quantity * price + fee` above `10^16`), `409` when the ledger state is what overflows (e.g. the resulting cash).
- Concurrent fills are serialised on the account row (`SELECT … FOR UPDATE` on PostgreSQL; a process-local lock for the single-process SQLite dev setup), so two simultaneous SELLs of the same unit cannot both pass the holdings check.
- Idempotency is keyed on the trade ledger, and `POST /reset` deletes it. Replaying an `order_id` that was recorded *before* a reset therefore records it again (`201`). That is intentional — reset is a demo operation that clears the history, not a way to undo a trade while keeping its id — but it means the guarantee is "at most one recorded trade per `order_id` *since the last reset*".
- A fresh database is seeded with one account holding `PORTFOLIO_STARTING_BALANCE` (10,000 USDT).

## Fault isolation (README §4.3)

Mark prices come from the Market Data Service (`GET /prices/{SYMBOL}`, e.g. `GET /prices/BTCUSDT`). If Market Data is unreachable, `GET /positions` and `GET /performance` **do not fail**:

1. the last known price seen for that symbol is used, else
2. the position's average entry price is used (so unrealised PnL is `0`),

and the response is flagged with `"mark_price_source": "fallback"` (`"market_data"` when a live price was used). In `GET /positions` the flag is **per position**, so a live mark is never reported as a fallback (or vice versa); in `GET /performance` it is the aggregate — `fallback` if any mark degraded. Only a genuine market price is remembered as "last known": the fabricated entry-price fallback is never cached, so a later BUY that moves the average entry cannot resurface as a stale non-zero PnL. A price that is non-finite, non-positive or absurdly large is treated exactly like an outage. Recording trades never needs a market price, so a Market Data outage cannot corrupt the book. Set `PORTFOLIO_MARKET_DATA_STRICT=true` to answer `503` instead, if a caller would rather fail than read a degraded number.

The Prometheus gauge `atb_portfolio_equity_usd` is refreshed on every ledger change and again right before `/metrics` is scraped (from cached prices only, so a scrape never blocks on the network).

## Configuration (env vars, prefix `PORTFOLIO_`)

| Variable | Default | Notes |
|---|---|---|
| `PORTFOLIO_DATABASE_URL` | `sqlite:///./portfolio.db` | PostgreSQL in Docker (`postgresql+psycopg2://…`) |
| `PORTFOLIO_MARKET_DATA_URL` | `http://localhost:8001` | Direct service URL, not the gateway |
| `PORTFOLIO_STARTING_BALANCE` | `10000` | Virtual USDT the account starts (and resets) with |
| `PORTFOLIO_HTTP_TIMEOUT_S` | `5.0` | Timeout per Market Data call |
| `PORTFOLIO_HTTP_RETRIES` | `2` | Extra attempts on a transport error (reads only, so retrying is safe) |
| `PORTFOLIO_MARKET_DATA_STRICT` | `false` | `true` → `503` instead of a fallback mark price |
| `PORTFOLIO_LOG_LEVEL` | `INFO` | Root log level |

## Layout

```
app/
├── api.py                 # REST endpoints
├── repository.py          # ledger math: avg entry, realised PnL, equity, win rate, reset
├── service.py             # mark-to-market with graceful degradation + equity gauge
├── market.py              # Market Data HTTP client (httpx + tenacity, symbol → URL form)
├── schemas.py             # pydantic models; money serialised to 8-dp strings
├── models.py              # ORM: accounts, positions, trades
├── db.py / config.py      # engine + session dependency; settings
├── logging.py             # JSON logs with service, request_id, level, timestamp
├── metrics.py             # atb_portfolio_equity_usd
└── factory.py / main.py   # app wiring, /metrics, ASGI entrypoint
alembic/versions/0001_initial.py
tests/                     # ledger unit tests, API tests, Market Data client tests,
                           # and an integration test driving Trading's real PortfolioClient
```

## Run

```bash
cd backend/services/portfolio
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

alembic upgrade head     # optional: the app also creates tables on startup
uvicorn app.main:app --port 8004
```

## Test

```bash
pytest                                   # unit + API + integration tests, coverage gate ≥ 70 %
ruff check . && ruff format --check .
bandit -c pyproject.toml -r app
```

## Docker

```bash
docker build -t atb-portfolio .
docker run --rm -p 8004:8000 \
  -e PORTFOLIO_MARKET_DATA_URL=http://host.docker.internal:8001 atb-portfolio
```
