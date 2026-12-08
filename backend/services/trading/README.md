# Trading (Order Execution) Service

Owner: **Taingchhay**. Turns strategy signals into simulated orders, applying risk rules (root README §3.3, checklist A3).

## Status

| Part | State |
|---|---|
| Domain logic: risk engine, `BrokerAdapter` + `PaperBroker`, order decision flow, order events | ✅ Written, 100 % unit-test coverage |
| API contract (draft) | ✅ [`docs/api/trading.openapi.yaml`](../../../docs/api/trading.openapi.yaml) (needs the team contract session) |
| Event format | ✅ **Agreed** with Somnang: [`docs/events/order-events.md`](../../../docs/events/order-events.md) |
| FastAPI app: `POST/GET /orders`, `/orders/{id}`, `GET/PUT /risk-rules`, `/health` (checks the DB), `/metrics` | ✅ |
| HTTP calls to Portfolio + Market Data (timeout + retry, `X-Request-ID` forwarded) | ✅ Matches both real services: Market Data (`GET /prices/BTC/USDT`) and Portfolio (`/balance`, `/positions`, `/performance`, `POST /trades`) |
| `trading-db`: SQLAlchemy tables `orders` + `risk_rules`, Alembic migration `0001` | ✅ SQLite locally, Postgres in Docker. Migration tested against the models |
| RabbitMQ publisher (aio-pika, `atb.events`, persistent, `message_id` = `event_id`) | ✅ Tested with a fake broker. Not yet run against a real RabbitMQ (no Compose yet, Inike C1) |
| JSON logs with `request_id`; request metrics + `atb_orders_total` | ✅ Same log format as Strategy/Notification |
| Dockerfile (slim, non-root, healthcheck, runs migrations on start) | ✅ Written, passes the non-root check. ⚠️ Not built yet (no Docker on this laptop) |
| Integration test Trading → Portfolio | ✅ `tests/integration/`, real Trading against a running Portfolio over HTTP (skipped unless `TRADING_IT_PORTFOLIO_URL` is set). 4/4 pass locally |

## Layout

```
app/main.py            # ASGI entrypoint: uvicorn app.main:app
app/factory.py         # create_app(): settings, DB, clients, publisher, middleware, routes
app/api.py             # REST endpoints
app/service.py         # place_order(): fetch price + account → decide → record trade → store → publish
app/clients.py         # Market Data + Portfolio HTTP clients (timeout, retry); all response parsing
app/db.py              # engine, session factory, ORM tables
app/store.py           # trading-db access: orders + risk rules
app/publisher.py       # RabbitMQPublisher, LogPublisher (when RabbitMQ isn't configured)
app/logging.py         # JSON logs + X-Request-ID middleware
app/config.py          # settings from TRADING_* env vars
alembic/               # migrations (0001: orders + risk_rules)
app/domain/            # pure logic: no HTTP, no DB
├── models.py          # OrderRequest, RiskRules, AccountSnapshot, Fill, OrderResult, enums
├── broker.py          # BrokerAdapter interface + PaperBroker (fee + slippage)
├── risk.py            # evaluate(): max position %, max open positions, balance, sell-what-you-hold; stop-loss
├── execution.py       # process_order(): price check → quote → risk → fill; reject_order()
└── events.py          # order.filled / order.rejected message builder
tests/unit/            # domain, store, publisher, migration tests
tests/api/             # API tests on in-memory SQLite; Market Data + Portfolio faked with httpx.MockTransport
tests/integration/     # Trading -> real Portfolio over HTTP (needs TRADING_IT_PORTFOLIO_URL)
```

## Run the service locally

```bash
alembic upgrade head                   # creates ./trading.db (the app also creates missing tables itself)
uvicorn app.main:app --reload          # http://localhost:8000/docs
```

In Docker the container runs `alembic upgrade head` before starting uvicorn.

| Env var | Default | Meaning |
|---|---|---|
| `TRADING_DATABASE_URL` | `sqlite:///./trading.db` | e.g. `postgresql+psycopg://trading:***@trading-db:5432/trading` in Docker |
| `TRADING_MARKET_DATA_URL` | `http://market:8000` | Market Data Service (host name as in the gateway config) |
| `TRADING_PORTFOLIO_URL` | `http://portfolio:8000` | Portfolio Service |
| `TRADING_HTTP_TIMEOUT_S` | `3.0` | Timeout per downstream call |
| `TRADING_HTTP_RETRIES` | `3` | Attempts per call (reads: network errors + 5xx; `POST /trades`: only when the connection failed) |
| `TRADING_FEE_PCT` / `TRADING_SLIPPAGE_PCT` | `0.1` / `0.05` | PaperBroker fee and slippage, in % |
| `TRADING_RABBITMQ_URL` | *(empty)* | e.g. `amqp://guest:guest@rabbitmq:5672/`. Empty: events are only logged |
| `TRADING_EVENTS_EXCHANGE` | `atb.events` | Topic exchange shared with Strategy |
| `TRADING_LOG_LEVEL` | `INFO` | |

Without Market Data and Portfolio running, every order comes back `REJECTED` with `DEPENDENCY_UNAVAILABLE`. That's the intended fault isolation.

## How an order is decided

1. The HTTP layer fetches the **market price** from Market Data and the **account snapshot** (cash, equity, open positions, quantity held) from Portfolio. If either call fails after retries → `reject_order(..., DEPENDENCY_UNAVAILABLE)`.
2. `process_order()`:
   - asks the broker for a **quote**. An invalid price gives `INVALID_PRICE`
   - runs the **risk engine** on the quote:
     - `SELL` more than held gives `INSUFFICIENT_POSITION`
     - `BUY` opening a new position when the open-position limit is reached gives `MAX_OPEN_ORDERS_REACHED`
     - `BUY` that makes the position worth more than `max_position_pct` of equity gives `MAX_POSITION_EXCEEDED`
     - `BUY` costing more than the cash available (fee included) gives `INSUFFICIENT_BALANCE`
   - if approved, **executes** the fill and sets the `stop_loss_price` for BUYs
3. The HTTP layer sends the fill to Portfolio (`POST /trades`). If that fails, the order is stored as `REJECTED` (`DEPENDENCY_UNAVAILABLE`). It's a paper fill, so nothing happened on an exchange. Then it saves the order to `trading-db` and publishes `order.filled` / `order.rejected` to RabbitMQ. A failed publish is logged and never fails the order.

All money is `Decimal` with 8 decimal places, never `float`.

## Run the tests

```bash
cd backend/services/trading
python -m venv .venv
.venv/Scripts/activate        # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements-dev.txt

pytest                        # unit + API tests, coverage gate (≥ 70 %)
ruff check . && ruff format --check .
bandit -c pyproject.toml -r app
pip-audit -r requirements.txt

# Integration with a running Portfolio Service (it gets reset, so use a throwaway one)
TRADING_IT_PORTFOLIO_URL=http://localhost:8004 pytest tests/integration --no-cov
```
