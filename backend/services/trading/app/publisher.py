"""Order event publishing (format agreed in docs/events/order-events.md).

Same approach as the Strategy Service's publisher: if RabbitMQ is down or not
configured, orders are still processed and the event is only logged.
"""

import logging
from typing import Protocol

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message

from app.domain.events import EXCHANGE, OrderEvent, to_message

log = logging.getLogger(__name__)


class EventPublisher(Protocol):
    async def start(self) -> None: ...

    async def close(self) -> None: ...

    async def publish(self, event: OrderEvent) -> None: ...


class LogPublisher:
    """Used when TRADING_RABBITMQ_URL is empty: events only go to the log."""

    async def start(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def publish(self, event: OrderEvent) -> None:
        routing_key, body = to_message(event)
        log.info("event %s (RabbitMQ not configured): %s", routing_key, body.decode())


class RabbitMQPublisher:
    """Persistent messages on the durable `atb.events` topic exchange."""

    def __init__(self, url: str, exchange: str = EXCHANGE) -> None:
        self.url = url
        self.exchange_name = exchange
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._exchange: aio_pika.abc.AbstractExchange | None = None

    @property
    def ready(self) -> bool:
        return self._exchange is not None

    async def start(self) -> None:
        try:
            self._connection = await aio_pika.connect_robust(self.url)
            channel = await self._connection.channel()
            self._exchange = await channel.declare_exchange(
                self.exchange_name, ExchangeType.TOPIC, durable=True
            )
        except Exception:
            # Startup must not crash the service: trading works without notifications.
            log.exception("rabbitmq connection failed; order events will be dropped")

    async def close(self) -> None:
        if self._connection is not None and not self._connection.is_closed:
            await self._connection.close()

    async def publish(self, event: OrderEvent) -> None:
        routing_key, body = to_message(event)
        if self._exchange is None:
            log.warning("rabbitmq not connected; dropping %s event %s", routing_key, event.event_id)
            return
        await self._exchange.publish(
            Message(
                body,
                content_type="application/json",
                delivery_mode=DeliveryMode.PERSISTENT,
                message_id=event.event_id,  # lets Notification drop duplicates
            ),
            routing_key=routing_key,
        )
