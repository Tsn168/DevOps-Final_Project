# Notification Service

Owner: **Somnang**. Consumes trading/strategy events from RabbitMQ and tells the team on Telegram, plus a daily PnL summary. It is the project's asynchronous path: if this service is down, trading keeps working and the messages wait in the queue (root README §3.6, checklist A5).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/notifications?limit=` | History of sent (or failed) messages, newest first |
| GET | `/settings` | Current Telegram preferences |
| PUT | `/settings` | Update subscribed events, chat ID, mute |
| POST | `/notifications/test` | Send a test message now (dashboard button) |
| POST | `/notifications/pipeline` | Jenkins build result → Telegram |
| GET | `/health` · `/metrics` | Health check · Prometheus metrics |

OpenAPI: `/docs` (and a frozen copy in [`docs/api/notification.openapi.yaml`](../../../docs/api/notification.openapi.yaml)).

## What it consumes

A durable queue `notification.events` on the shared topic exchange `atb.events`, bound to `order.*` and `strategy.signal` (format: [`docs/events/order-events.md`](../../../docs/events/order-events.md)).

| Event | Message |
|---|---|
| `order.filled` (BUY) | `🟢 BUY 0.01 BTC/USDT @ 97,250.00 (fee 0.97)` |
| `order.filled` (SELL) | `🔴 SELL 0.01 BTC/USDT @ 98,100.00 (fee 0.98)` |
| `order.rejected` | `⚠️ BUY 0.5 BTC/USDT rejected: MAX_POSITION_EXCEEDED` |
| `strategy.signal` | `📈 BTC/USDT BUY @ 97,250.12` |
| `pipeline` | `✅ Pipeline atb-main #42 success — <url>` |
| `daily.summary` | `📊 Daily summary — equity 10,123.45 USDT · …` |

Rules:

- A message is sent only if the event is **subscribed** and the service is **not muted**, and a chat ID is saved.
- Events whose `event_id` was already handled are dropped (at-least-once delivery → effectively-once notifications).
- Pipeline messages are operational: they always send, even when muted/unsubscribed.
- Delivery failures are stored as `FAILED` (visible in the dashboard) and counted in `atb_notifications_sent_total{status}`. The consumer acks either way; there is no infinite retry loop.

## Daily summary

Every day at `NOTIFICATION_DAILY_SUMMARY_HOUR_UTC` (default 00:00 UTC) the service calls Portfolio `GET /performance` and posts equity, realised/unrealised PnL and win rate. A Portfolio outage just skips that day's summary.

## Configuration (env vars, prefix `NOTIFICATION_`)

| Variable | Default | Notes |
|---|---|---|
| `NOTIFICATION_DATABASE_URL` | `sqlite:///./notification.db` | PostgreSQL in Docker |
| `NOTIFICATION_TELEGRAM_BOT_TOKEN` | empty | **Secret** — from env only, never git |
| `NOTIFICATION_PORTFOLIO_URL` | `http://localhost:8004` | Direct service URL |
| `NOTIFICATION_RABBITMQ_URL` | empty | Empty disables the consumer |
| `NOTIFICATION_EVENTS_QUEUE` | `notification.events` | Durable queue name |
| `NOTIFICATION_START_CONSUMER` | `true` | Set false in tests |
| `NOTIFICATION_DAILY_SUMMARY_ENABLED` | `true` | Background summary task |
| `NOTIFICATION_DAILY_SUMMARY_HOUR_UTC` | `0` | Hour of the day (UTC) |

Without a bot token, `POST /notifications/test` and `/pipeline` return a clear error; everything else still works.

## Layout

```
app/
├── consumer.py       # RabbitMQ consumer (order.*, strategy.signal)
├── service.py        # dedupe, subscription/mute rules, delivery + history
├── templates.py      # Telegram message text
├── telegram.py       # Bot API sender (token from env)
├── portfolio.py      # Portfolio /performance client for the daily summary
├── summary.py        # daily loop
├── schemas.py        # API models + incoming AMQP event bodies
├── models.py         # ORM: notifications, settings
├── api.py / factory.py
└── metrics.py        # atb_notifications_sent_total{status}
alembic/versions/0001_initial.py
tests/                # templates, API, service rules, consumer, Telegram, summary
```

## Run

```bash
cd backend/services/notification
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

export NOTIFICATION_TELEGRAM_BOT_TOKEN="123:abc"   # your own bot
alembic upgrade head                                # optional: app also creates tables
uvicorn app.main:app --port 8005
```

## Test

```bash
pytest                                   # unit + API tests, coverage gate ≥ 70 %
ruff check . && ruff format --check .
bandit -c pyproject.toml -r app
```

## Docker

```bash
docker build -t atb-notification .
docker run --rm -p 8005:8000 \
  -e NOTIFICATION_TELEGRAM_BOT_TOKEN=... \
  -e NOTIFICATION_RABBITMQ_URL=amqp://guest:guest@rabbitmq:5672/ \
  atb-notification
```
