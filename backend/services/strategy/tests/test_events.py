import asyncio
import json
from datetime import UTC, datetime
from decimal import Decimal

from app.domain.engine import SignalType
from app.events import NullPublisher, build_signal_event, to_message
from app.schemas import SignalOut


def make_signal() -> SignalOut:
    return SignalOut(
        id="sig-1",
        strategy_id="sma-btc",
        symbol="BTC/USDT",
        signal=SignalType.BUY,
        price=Decimal("97250.12345678"),
        indicators={"sma_fast": "97200.5", "sma_slow": "97000"},
        created_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
    )


def test_build_signal_event_shape():
    event = build_signal_event(make_signal(), request_id="req-123")
    assert event.event_type == "strategy.signal"
    assert event.source == "strategy"
    assert event.version == 1
    assert event.request_id == "req-123"
    assert event.signal.price == "97250.12345678"
    assert event.signal.signal == "BUY"


def test_to_message_returns_routing_key_and_persistent_json():
    event = build_signal_event(make_signal())
    routing_key, body, message_id = to_message(event)

    assert routing_key == "strategy.signal"
    assert message_id == event.event_id
    payload = json.loads(body)
    assert payload["event_type"] == "strategy.signal"
    assert payload["signal"]["symbol"] == "BTC/USDT"


def test_null_publisher_is_a_no_op():
    async def scenario() -> bool:
        publisher = NullPublisher()
        await publisher.start()
        published = await publisher.publish("strategy.signal", b"{}", "id-1")
        await publisher.close()
        return published

    assert asyncio.run(scenario()) is False
