import json
from decimal import Decimal

from app.domain.events import EXCHANGE, build_order_event, to_message
from app.domain.execution import process_order, reject_order
from app.domain.models import RejectReason
from tests.conftest import NOW, make_order


def test_filled_order_builds_order_filled_event(fresh_account, rules, broker):
    order = process_order(
        order_id="ord-1",
        order=make_order(quantity="0.005"),
        market_price=Decimal(100_000),
        account=fresh_account,
        rules=rules,
        broker=broker,
        now=NOW,
    )
    event = build_order_event(order, request_id="req-123")

    routing_key, body = to_message(event)
    payload = json.loads(body)

    assert EXCHANGE == "atb.events"
    assert routing_key == "order.filled"
    assert payload["event_type"] == "order.filled"
    assert payload["version"] == 1
    assert payload["source"] == "trading"
    assert payload["request_id"] == "req-123"
    assert payload["order"]["id"] == "ord-1"
    assert payload["order"]["fill_price"] == "100000.00000000"  # decimals as strings
    assert payload["occurred_at"].startswith("2026-12-01T10:00:00")


def test_rejected_order_builds_order_rejected_event():
    order = reject_order("ord-2", make_order(), RejectReason.INSUFFICIENT_BALANCE, "no cash", NOW)
    routing_key, body = to_message(build_order_event(order))
    payload = json.loads(body)

    assert routing_key == "order.rejected"
    assert payload["order"]["reject_reason"] == "INSUFFICIENT_BALANCE"
    assert payload["request_id"] is None


def test_each_event_gets_a_unique_id():
    order = reject_order("ord-3", make_order(), RejectReason.INVALID_PRICE, None, NOW)
    assert build_order_event(order).event_id != build_order_event(order).event_id
