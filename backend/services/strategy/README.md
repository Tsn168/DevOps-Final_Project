# Strategy Service

Owner: **Somnang**. The bot's brain: turns candles into BUY / SELL / HOLD signals, records them, places paper orders and publishes `strategy.signal` events (root README §3.2, checklist A2).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/strategies` | List strategies + config |
| PUT | `/strategies/{id}` | Update `symbol`, `enabled`, `params` (partial body) |
| GET | `/signals?symbol=&limit=` | Signal history, newest first |
| POST | `/strategies/{id}/run` | Evaluate one strategy now (demo button) |
| GET | `/health` · `/metrics` | Health check · Prometheus metrics |

OpenAPI: `/docs` (and a frozen copy in [`docs/api/strategy.openapi.yaml`](../../../docs/api/strategy.openapi.yaml)).

## How it decides

Every `STRATEGY_EVALUATION_INTERVAL_SECONDS` (default 30 s) the scheduler runs each **enabled** strategy:

1. `GET /candles/{symbol}?interval=1m&limit=...` on the **Market Data Service** (timeout + retries; a failure is logged and the strategy is skipped).
2. Compute SMA(fast) and SMA(slow) over closes, plus RSI if `params.rsi_period` is set.
3. `BUY` when SMA(fast) crosses **above** SMA(slow); `SELL` when it crosses **below**; else `HOLD`. The RSI filter vetoes buys when overbought and sells when oversold.
4. Store the signal in `strategy-db` and increment `atb_signals_total{signal}`.
5. On BUY/SELL: `POST /orders` on the **Trading Service** with `quantity = params.trade_quantity`, then publish `strategy.signal` to RabbitMQ. If either dependency is down the signal is still stored and returned (fault isolation).

`POST /strategies/{id}/run` performs the same steps once, so the dashboard's "Run now" button works without waiting for the loop.

| Param | Default | Meaning |
|---|---|---|
| `sma_fast` | 9 | Fast SMA period |
| `sma_slow` | 21 | Slow SMA period (must be > fast) |
| `rsi_period` | unset | Enables the RSI filter when present |
| `rsi_overbought` | 70 | Block BUYs while RSI is at or above |
| `rsi_oversold` | 30 | Block SELLs while RSI is at or below |
| `trade_quantity` | 0.01 | Base quantity sent with each order |

A fresh database is seeded with one enabled strategy `sma-btc` (BTC/USDT, 9/21).

## Configuration (env vars, prefix `STRATEGY_`)

| Variable | Default | Notes |
|---|---|---|
| `STRATEGY_DATABASE_URL` | `sqlite:///./strategy.db` | PostgreSQL in Docker |
| `STRATEGY_MARKET_DATA_URL` | `http://localhost:8001` | Direct service URL, not the gateway |
| `STRATEGY_TRADING_URL` | `http://localhost:8003` | Direct service URL |
| `STRATEGY_RABBITMQ_URL` | empty | Empty disables publishing (signals still stored) |
| `STRATEGY_EVALUATION_INTERVAL_SECONDS` | `30` | `0` disables the scheduler |
| `STRATEGY_CANDLE_INTERVAL` | `1m` | Stored/served candle interval |
| `STRATEGY_START_SCHEDULER` | `true` | Set false in tests |

## Layout

```
app/
├── domain/indicators.py   # SMA + Wilder RSI on Decimal
├── domain/engine.py       # crossover + RSI filter, StrategyParams, Candle
├── clients.py             # Market Data / Trading HTTP clients (httpx + tenacity)
├── events.py              # strategy.signal event + RabbitMQ publisher
├── service.py             # evaluate one strategy end to end
├── scheduler.py           # background evaluation loop
├── api.py / factory.py    # FastAPI routes + app wiring
├── models.py              # ORM: strategies, signals
└── metrics.py             # atb_signals_total{signal}
alembic/versions/0001_initial.py
tests/                     # unit + API + scheduler + HTTP client tests
```

## Run

```bash
cd backend/services/strategy
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

alembic upgrade head     # optional: the app also creates tables on startup
uvicorn app.main:app --port 8001
```

## Test

```bash
pytest                                   # unit + API tests, coverage gate ≥ 70 %
ruff check . && ruff format --check .
bandit -c pyproject.toml -r app
```

## Docker

```bash
docker build -t atb-strategy .
docker run --rm -p 8001:8000 -e STRATEGY_MARKET_DATA_URL=http://host.docker.internal:8001 atb-strategy
```
