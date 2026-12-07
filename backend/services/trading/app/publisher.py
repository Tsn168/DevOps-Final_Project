"""Order event publishing.

LogPublisher only logs the event. A RabbitMQ publisher (aio-pika, exchange
`atb.events`) with the same `publish` method replaces it once RabbitMQ is in
docker-compose.yml (C1, Inike).
"""

import logging
from typing import Protocol

from app.domain.events import OrderEvent, to_message

log = logging.getLogger(__name__)


class EventPublisher(Protocol):
    async def publish(self, event: OrderEvent) -> None: ...


class LogPublisher:
    async def publish(self, event: OrderEvent) -> None:
        routing_key, body = to_message(event)
        log.info("event %s (RabbitMQ not connected yet): %s", routing_key, body.decode())
