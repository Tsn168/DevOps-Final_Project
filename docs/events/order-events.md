# Order events (`order.filled`, `order.rejected`): DRAFT

**Status:** proposal by Taingchhay (Trading). **To be agreed with Somnang** (Notification Service consumer) in the API contract session (README D1). Implemented in `backend/services/trading/app/domain/events.py`.

## Transport

| Item | Value |
|---|---|
| Broker | RabbitMQ |
| Exchange | `atb.events`, type **topic**, durable (shared with `strategy.signal` from the Strategy Service) |
| Routing keys | `order.filled`, `order.rejected` |
| Publisher | Trading Service, after the order is saved to `trading-db` |
| Consumer | Notification Service: a durable queue (e.g. `notification.events`) bound to `order.*` and `strategy.signal` |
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

## Suggested Telegram messages (Notification Service)

- `order.filled` BUY: `🟢 BUY 0.01 BTC/USDT @ 97,250.00 (fee 0.97)`
- `order.filled` SELL: `🔴 SELL 0.01 BTC/USDT @ 98,100.00 (fee 0.98)`
- `order.rejected`: `⚠️ BUY 0.5 BTC/USDT rejected: MAX_POSITION_EXCEEDED`

## Questions for Somnang

1. Is one shared `atb.events` topic exchange OK for both Strategy and Trading events?
2. Does Notification need anything beyond the `order` object (e.g. current equity)? If so, it calls Portfolio itself rather than us adding it here.
3. Queue name and dead-letter queue on your side?
