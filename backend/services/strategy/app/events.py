"""RabbitMQ publisher for `strategy.signal` events (format in docs/events/order-events.md)."""

import logging
import uuid
from datetime import datetime
from typing import Literal, Protocol

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from pydantic import BaseModel, Field

from app.schemas import SignalOut

logger = logging.getLogger(__name__)

EXCHANGE = "atb.events"  # shared topic exchange with the Trading Service
EVENT_VERSION = 1
ROUTING_KEY = "strategy.signal"


class SignalPayload(BaseModel):
    id: str
    strategy_id: str
    symbol: str
    signal: str
    price: str
    indicators: dict[str, str]


class StrategySignalEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: Literal["strategy.signal"] = "strategy.signal"
    version: int = EVENT_VERSION
    occurred_at: datetime
    source: Literal["strategy"] = "strategy"
    request_id: str | None = None
    signal: SignalPayload


def build_signal_event(signal: SignalOut, request_id: str | None = None) -> StrategySignalEvent:
    return StrategySignalEvent(
        occurred_at=signal.created_at,
        request_id=request_id,
        signal=SignalPayload(
            id=signal.id,
            strategy_id=signal.strategy_id,
            symbol=signal.symbol,
            signal=signal.signal.value,
            price=str(signal.price),
            indicators=signal.indicators,
        ),
    )


def to_message(event: StrategySignalEvent) -> tuple[str, bytes, str]:
    """Returns (routing_key, body, message_id) for a persistent AMQP message."""
    return ROUTING_KEY, event.model_dump_json().encode(), event.event_id


class EventPublisher(Protocol):
    async def start(self) -> None: ...

    async def close(self) -> None: ...

    async def publish(self, routing_key: str, body: bytes, message_id: str) -> bool: ...


class NullPublisher:
    """Used when RabbitMQ isn't configured; publishing silently does nothing."""

    async def start(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def publish(self, routing_key: str, body: bytes, message_id: str) -> bool:
        return False


class RabbitMQPublisher:
    """Durable topic-exchange publisher with an explicit `ready` flag.

    If RabbitMQ is down the service keeps trading: publishing returns False and
    the failure is logged (fault isolation, README §4.3).
    """

    def __init__(self, url: str, exchange: str = EXCHANGE) -> None:
        self.url = url
        self.exchange_name = exchange
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._exchange: aio_pika.abc.AbstractExchange | None = None

    async def start(self) -> None:
        try:
            self._connection = await aio_pika.connect_robust(self.url)
            self._exchange = await self._connection.declare_exchange(
                self.exchange_name, ExchangeType.TOPIC, durable=True
            )
        except Exception:  # noqa: BLE001 - startup must not crash the service
            logger.exception("rabbitmq connection failed; events will be dropped")

    async def close(self) -> None:
        if self._connection is not None and not self._connection.is_closed:
            await self._connection.close()

    @property
    def ready(self) -> bool:
        return self._exchange is not None

    async def publish(self, routing_key: str, body: bytes, message_id: str) -> bool:
        if self._exchange is None:
            logger.warning("rabbitmq not connected; dropping %s event %s", routing_key, message_id)
            return False
        try:
            await self._exchange.publish(
                Message(
                    body,
                    content_type="application/json",
                    delivery_mode=DeliveryMode.PERSISTENT,
                    message_id=message_id,
                ),
                routing_key=routing_key,
            )
            return True
        except Exception:  # noqa: BLE001 - never fail a trade because of the event bus
            logger.exception("failed to publish %s event %s", routing_key, message_id)
            return False
