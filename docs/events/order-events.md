# Event contract (`order.filled`, `order.rejected`, `strategy.signal`)

**Status:** **agreed** (Taingchhay, Trading → Somnang, Notification, 2026-12-07). Implemented by the publishers in `backend/services/trading/app/domain/events.py` and `backend/services/strategy/app/events.py`, and by the consumer in `backend/services/notification/app/consumer.py`.

## Transport

| Item | Value |
|---|---|
| Broker | RabbitMQ |
| Exchange | `atb.events`, type **topic**, durable (shared with `strategy.signal` from the Strategy Service) |
| Routing keys | `order.filled`, `order.rejected` |
| Publisher | Trading Service, after the order is saved to `trading-db` |
| Consumer | Notification Service: durable queue `notification.events`, bound to `order.*` and `strategy.signal` |
| Delivery | Persistent messages (`delivery_mode=2`), `content_type=application/json` |
| Message ID | AMQP `message_id` = `event_id`, so consumers can drop duplicates |

If RabbitMQ is down, the order is **still processed and saved**. Publishing failure is logged and counted, but never rejects a trade (fault isolation, README §4.3).

## Body

```json
{
  "event_id": "5b0e7c1e-3f7a-4a7e-9a55-0b5c3f1f9d21",
  "event_type": "order.filled",
  "version": 1,
  "occurred_at": "2026-12-01T10:00:00Z",
  "source": "trading",
  "request_id": "req-123",
  "order": {
    "id": "ord-1",
    "symbol": "BTC/USDT",
    "side": "BUY",
    "quantity": "0.01",
    "status": "FILLED",
    "fill_price": "97250.00000000",
    "fee": "0.97250000",
    "notional": "972.50000000",
    "stop_loss_price": "92387.50000000",
    "reject_reason": null,
    "reject_detail": null,
    "signal_id": "sig-42",
    "created_at": "2026-12-01T10:00:00Z"
  }
}
```

`order.rejected` has the same shape, with `status: "REJECTED"`, the price fields `null`, and `reject_reason` / `reject_detail` set. The `reject_reason` values are listed in [`docs/api/trading.openapi.yaml`](../api/trading.openapi.yaml).

| Field | Meaning |
|---|---|
| `event_id` | UUID, unique per event |
| `event_type` | Same as the routing key |
| `version` | Schema version. A breaking change bumps it; consumers ignore versions they don't know |
| `occurred_at` | When the order was decided (UTC) |
| `request_id` | The gateway `X-Request-ID`, so the event can be traced in Loki |
| `order` | Exactly the `Order` object returned by `GET /orders/{id}` |

Money and quantities are **strings** (8 decimal places).

## Strategy signals (`strategy.signal`)

Published by the Strategy Service after a signal is stored — **only for BUY and SELL** (HOLD signals would flood the queue every interval). Same envelope as the order events:

```json
{
  "event_id": "0f6f9a52-6a4b-4f6e-9f6b-3a1d1e7c2b10",
  "event_type": "strategy.signal",
  "version": 1,
  "occurred_at": "2026-12-01T10:00:00Z",
  "source": "strategy",
  "request_id": "req-123",
  "signal": {
    "id": "sig-42",
    "strategy_id": "sma-btc",
    "symbol": "BTC/USDT",
    "signal": "BUY",
    "price": "97250.12345678",
    "indicators": { "sma_fast": "97200.5", "sma_slow": "97000.0", "rsi": "48.2" }
  }
}
```

`signal` matches the `Signal` object returned by `GET /signals` (indicators are extra debug context). Notification only needs `symbol`, `signal` and `price`.

## Telegram messages (implemented in the Notification Service)

- `order.filled` BUY: `🟢 BUY 0.01 BTC/USDT @ 97,250.00 (fee 0.97)`
- `order.filled` SELL: `🔴 SELL 0.01 BTC/USDT @ 98,100.00 (fee 0.98)`
- `order.rejected`: `⚠️ BUY 0.5 BTC/USDT rejected: MAX_POSITION_EXCEEDED`
- `strategy.signal`: `📈 BTC/USDT BUY @ 97,250.12`
- Pipeline (from Jenkins): `✅ Pipeline atb-main #42 success — <url>`

## Answers from Somnang (Notification Service)

1. **Yes** — one shared `atb.events` topic exchange for both Strategy and Trading events.
2. **No extra fields needed.** Notification sends from the event body only. It calls Portfolio (`GET /performance`) separately for the daily PnL summary, not on every event.
3. Queue: durable **`notification.events`**, bindings `order.*` and `strategy.signal`, `prefetch_count=10`. No dead-letter queue for now: a malformed or unhandled message is logged and acked (delivery failures are recorded as `FAILED` in the dashboard), so they cannot block the queue. A DLX can be added later without changing the message format.

## Consumer rules (Notification Service)

- **Dedupe:** a notification whose `event_id` already exists is dropped (at-least-once delivery → effectively-once notifications).
- **Preferences:** skipped when muted, when the event type isn't subscribed, or when no Telegram chat ID is saved.
- **Pipeline messages always send** (operational alerts), regardless of mute/subscriptions.
- **Fault isolation:** Telegram failures are recorded with status `FAILED`; the message is acked so a broken token never loops forever.
