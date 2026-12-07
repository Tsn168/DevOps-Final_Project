# Trading (Order Execution) Service

Owner: **Taingchhay**. Turns strategy signals into simulated orders, applying risk rules (root README §3.3, checklist A3).

## Status

| Part | State |
|---|---|
| Domain logic: risk engine, `BrokerAdapter` + `PaperBroker`, order decision flow, order events | ✅ Written, 100 % unit-test coverage |
| API contract (draft) | ✅ [`docs/api/trading.openapi.yaml`](../../../docs/api/trading.openapi.yaml) (needs the team contract session) |
| Event format (draft) | ✅ [`docs/events/order-events.md`](../../../docs/events/order-events.md) (needs agreement with Somnang) |
| FastAPI app: `POST/GET /orders`, `/orders/{id}`, `GET/PUT /risk-rules`, `/health`, `/metrics` (`atb_orders_total`) | ✅ Written, API tests against a fake Portfolio + Market Data. Move onto `backend/service-template/` (A0, Inike) when it exists, for JSON logs + request metrics |
| HTTP calls to Portfolio + Market Data (timeout + retry, `X-Request-ID` forwarded) | ✅ Written. Response shapes are **assumed** (`app/clients.py`) until Rayu and Inike confirm them |
| Storage | ⚠️ In memory (`app/store.py`), so orders are lost on restart. ⏳ `trading-db` once the template's SQLAlchemy/Alembic setup exists |
| RabbitMQ publisher | ⚠️ `LogPublisher` only logs events. ⏳ aio-pika publisher once RabbitMQ is in `docker-compose.yml` (C1, Inike) |
| Dockerfile | ⏳ Will follow the template's Dockerfile |

## Layout

```
app/main.py            # FastAPI app factory, /health, /metrics
app/api.py             # REST endpoints
app/service.py         # place_order(): fetch price + account → decide → record trade → store → publish
app/clients.py         # Market Data + Portfolio HTTP clients (timeout, retry); all response parsing
app/store.py           # in-memory orders + risk rules (→ trading-db later)
app/publisher.py       # event publisher (logs only → RabbitMQ later)
app/config.py          # settings from env vars
app/domain/            # pure logic: no HTTP, no DB
├── models.py          # OrderRequest, RiskRules, AccountSnapshot, Fill, OrderResult, enums
├── broker.py          # BrokerAdapter interface + PaperBroker (fee + slippage)
├── risk.py            # evaluate(): max position %, max open positions, balance, sell-what-you-hold; stop-loss
├── execution.py       # process_order(): price check → quote → risk → fill; reject_order()
└── events.py          # order.filled / order.rejected message builder
tests/unit/            # pytest unit tests for the domain
tests/api/             # API tests; Market Data + Portfolio faked with httpx.MockTransport
```

## Run the service locally

```bash
uvicorn app.main:app --reload          # http://localhost:8000/docs
```

| Env var | Default | Meaning |
|---|---|---|
| `MARKET_DATA_URL` | `http://market-data:8000` | Market Data Service |
| `PORTFOLIO_URL` | `http://portfolio:8000` | Portfolio Service |
| `HTTP_TIMEOUT_S` | `3.0` | Timeout per downstream call |
| `HTTP_RETRIES` | `3` | Attempts per call (reads: network errors + 5xx; `POST /trades`: only when the connection failed) |
| `PAPER_FEE_PCT` / `PAPER_SLIPPAGE_PCT` | `0.1` / `0.05` | PaperBroker fee and slippage, in % |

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
3. The HTTP layer sends the fill to Portfolio (`POST /trades`). If that fails, the order is stored as `REJECTED` (`DEPENDENCY_UNAVAILABLE`). It's a paper fill, so nothing happened on an exchange. Then it stores the order and publishes the event. A failed publish is logged and never fails the order.

All money is `Decimal` with 8 decimal places, never `float`.

## Run the tests

```bash
cd backend/services/trading
python -m venv .venv
.venv/Scripts/activate        # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements-dev.txt

pytest                        # unit tests + coverage gate (≥ 70 %)
ruff check . && ruff format --check .
bandit -c pyproject.toml -r app
```
