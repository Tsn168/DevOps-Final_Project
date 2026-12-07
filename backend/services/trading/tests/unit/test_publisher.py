import asyncio
import logging
from datetime import UTC, datetime
from decimal import Decimal

from aio_pika import DeliveryMode, ExchangeType

from app import publisher as publisher_module
from app.domain.events import build_order_event
from app.domain.models import OrderResult, OrderSide, OrderStatus
from app.publisher import LogPublisher, RabbitMQPublisher

ORDER = OrderResult(
    id="o1",
    symbol="BTC/USDT",
    side=OrderSide.BUY,
    quantity=Decimal("0.01"),
    status=OrderStatus.FILLED,
    fill_price=Decimal(100),
    fee=Decimal(0),
    notional=Decimal(1),
    created_at=datetime(2026, 12, 1, tzinfo=UTC),
)
EVENT = build_order_event(ORDER, request_id="req-1")


class FakeExchange:
    def __init__(self) -> None:
        self.published = []

    async def publish(self, message, routing_key):
        self.published.append((message, routing_key))


class FakeChannel:
    def __init__(self, exchange: FakeExchange) -> None:
        self.exchange = exchange
        self.declared = None

    async def declare_exchange(self, name, type_, durable):
        self.declared = (name, type_, durable)
        return self.exchange


class FakeConnection:
    def __init__(self, channel: FakeChannel) -> None:
        self._channel = channel
        self.is_closed = False

    async def channel(self):
        return self._channel

    async def close(self):
        self.is_closed = True


def test_log_publisher_logs_the_event(caplog):
    with caplog.at_level(logging.INFO, logger="app.publisher"):
        asyncio.run(LogPublisher().publish(EVENT))
    assert "order.filled" in caplog.text


def test_rabbitmq_publisher_declares_exchange_and_sends_persistent_message(monkeypatch):
    exchange = FakeExchange()
    channel = FakeChannel(exchange)
    connection = FakeConnection(channel)

    async def connect_robust(url):
        assert url == "amqp://rabbit"
        return connection

    monkeypatch.setattr(publisher_module.aio_pika, "connect_robust", connect_robust)
    pub = RabbitMQPublisher("amqp://rabbit")

    async def scenario():
        await pub.start()
        await pub.publish(EVENT)
        await pub.close()

    asyncio.run(scenario())

    assert pub.ready
    assert channel.declared == ("atb.events", ExchangeType.TOPIC, True)
    message, routing_key = exchange.published[0]
    assert routing_key == "order.filled"
    assert message.message_id == EVENT.event_id
    assert message.delivery_mode == DeliveryMode.PERSISTENT
    assert message.content_type == "application/json"
    assert b'"request_id":"req-1"' in message.body
    assert connection.is_closed


def test_rabbitmq_down_at_startup_does_not_crash(monkeypatch, caplog):
    async def connect_robust(url):
        raise ConnectionRefusedError("rabbitmq down")

    monkeypatch.setattr(publisher_module.aio_pika, "connect_robust", connect_robust)
    pub = RabbitMQPublisher("amqp://rabbit")

    async def scenario():
        await pub.start()
        await pub.publish(EVENT)  # dropped with a warning, no exception
        await pub.close()

    with caplog.at_level(logging.WARNING, logger="app.publisher"):
        asyncio.run(scenario())

    assert not pub.ready
    assert "dropping order.filled" in caplog.text
