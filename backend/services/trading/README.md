# Trading (Order Execution) Service

Owner: **Taingchhay**. Turns strategy signals into simulated orders, applying risk rules (root README §3.3, checklist A3).

## Status

| Part | State |
|---|---|
| Domain logic: risk engine, `BrokerAdapter` + `PaperBroker`, order decision flow, order events | ✅ Written, 100 % unit-test coverage |
| API contract (draft) | ✅ [`docs/api/trading.openapi.yaml`](../../../docs/api/trading.openapi.yaml) (needs the team contract session) |
| Event format (draft) | ✅ [`docs/events/order-events.md`](../../../docs/events/order-events.md) (needs agreement with Somnang) |
| FastAPI app, `/health`, `/metrics`, JSON logs | ⏳ Waiting for `backend/service-template/` (A0, Inike) |
| `trading-db` schema + Alembic migration | ⏳ Waiting for the template's SQLAlchemy/Alembic setup |
| HTTP calls to Portfolio + Market Data (timeout/retry) | ⏳ Waiting for the template's HTTP client helper, then Portfolio (Rayu) and Market Data (Inike) |
| RabbitMQ publisher | ⏳ Waiting for RabbitMQ in `docker-compose.yml` (C1, Inike) |
| Dockerfile | ⏳ Will follow the template's Dockerfile |

## Layout

```
app/domain/            # pure logic: no HTTP, no DB
├── models.py          # OrderRequest, RiskRules, AccountSnapshot, Fill, OrderResult, enums
├── broker.py          # BrokerAdapter interface + PaperBroker (fee + slippage)
├── risk.py            # evaluate(): max position %, max open positions, balance, sell-what-you-hold; stop-loss
├── execution.py       # process_order(): price check → quote → risk → fill; reject_order()
└── events.py          # order.filled / order.rejected message builder
tests/unit/            # pytest unit tests for all of the above
```

## How an order is decided

1. The HTTP layer (to be added) fetches the **market price** from Market Data and the **account snapshot** (cash, equity, open positions, quantity held) from Portfolio. If either call fails after retries → `reject_order(..., DEPENDENCY_UNAVAILABLE)`.
2. `process_order()`:
   - asks the broker for a **quote**. An invalid price gives `INVALID_PRICE`
   - runs the **risk engine** on the quote:
     - `SELL` more than held gives `INSUFFICIENT_POSITION`
     - `BUY` opening a new position when the open-position limit is reached gives `MAX_OPEN_ORDERS_REACHED`
     - `BUY` that makes the position worth more than `max_position_pct` of equity gives `MAX_POSITION_EXCEEDED`
     - `BUY` costing more than the cash available (fee included) gives `INSUFFICIENT_BALANCE`
   - if approved, **executes** the fill and sets the `stop_loss_price` for BUYs
3. The HTTP layer stores the order, sends the fill to Portfolio (`POST /trades`), and publishes the event.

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
