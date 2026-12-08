# Integration tests

Cross-service tests: they check the **HTTP contract between two services**, not
one service in isolation (README §7: *"Each service-to-service call is tested by
the caller's owner"*).

| File | Caller → callee | Owner |
|---|---|---|
| `test_strategy_to_marketdata.py` | Strategy → Market Data (candles route, OHLCV shape, crossover) | Somnang |
| `test_strategy_to_trading.py` | Strategy → Trading → Portfolio (BUY becomes a filled order + position) | Somnang |

Add a file per new service-to-service call; the caller's owner writes it.

## How it runs

The services are started as **separate processes** — each is packaged as `app`,
so importing two in one interpreter would collide. The harness (`conftest.py`)
picks free ports, waits for `/health`, runs the test, then tears the services
down. Nothing needs Docker.

```bash
cd backend
.venv/bin/python -m pytest tests/integration -q
```

## The fake exchange

`fake_exchange_app.py` starts the **real** Market Data service and replaces only
`ccxt`. It serves 25 flat candles and one jump, so SMA(9) crosses above SMA(21)
deterministically — the tests never depend on the live market.

```python
CLOSES = [Decimal(100)] * 25 + [Decimal(110)]
```

Everything else is real: the routes, the database, the JSON parsing, the
Strategy engine, the Trading risk rules and the Portfolio ledger.

## Postman

`postman/atb.postman_collection.json` covers all five services (26 requests).
Run it against `scripts/run-backend.sh`:

```bash
npx newman run backend/tests/integration/postman/atb.postman_collection.json
```

Variables default to `http://localhost:800x` (the ports `run-backend.sh` uses).
For the gateway, set `marketUrl={{gatewayUrl}}/market` etc., or edit the
`gatewayUrl` variable.

## What these tests still don't cover

- **Notification** — it consumes RabbitMQ, so a real test needs a broker. Its
  unit tests (58) cover the formatting and preference rules with a fake sender.
- **A deployed environment** — that is Jenkins' staging/production smoke tests.

## Linting

`ruff.toml` here applies only to this folder (each service keeps its own
`pyproject.toml`). `S603` is ignored in `conftest.py`: the harness launches this
interpreter with a fixed argument list, no user input.
