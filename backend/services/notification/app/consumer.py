"""RabbitMQ consumer: order.* and strategy.signal from the shared topic exchange."""

import logging

import aio_pika
from aio_pika import ExchangeType
from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.repository import get_or_create_settings
from app.schemas import IncomingEvent
from app.service import handle_event
from app.telegram import TelegramSender

logger = logging.getLogger(__name__)

BINDINGS = ("order.*", "strategy.signal")


class EventConsumer:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker[Session],
        telegram: TelegramSender,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.telegram = telegram
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._consumer_tag: str | None = None

    async def start(self) -> None:
        if not self.settings.rabbitmq_url:
            logger.info("rabbitmq not configured; consumer disabled")
            return
        try:
            self._connection = await aio_pika.connect_robust(self.settings.rabbitmq_url)
            channel = await self._connection.channel()
            await channel.set_qos(prefetch_count=10)

            exchange = await channel.declare_exchange(
                self.settings.events_exchange, ExchangeType.TOPIC, durable=True
            )
            queue = await channel.declare_queue(self.settings.events_queue, durable=True)
            for routing_key in BINDINGS:
                await queue.bind(exchange, routing_key=routing_key)

            consumer = await queue.consume(self._on_message)
            self._consumer_tag = consumer.consumer_tag
            logger.info("consuming %s from %s", BINDINGS, self.settings.events_queue)
        except Exception:  # noqa: BLE001 - the REST API must stay available
            logger.exception("rabbitmq consumer failed to start")

    async def stop(self) -> None:
        if self._connection is not None and not self._connection.is_closed:
            await self._connection.close()
        self._connection = None
        self._consumer_tag = None

    async def _on_message(self, message: aio_pika.abc.AbstractIncomingMessage) -> None:
        async with message.process(requeue=False):
            try:
                event = IncomingEvent.model_validate_json(message.body)
            except ValidationError as exc:
                logger.warning("dropping malformed event: %s", exc)
                return

            with self.session_factory() as session:
                settings = get_or_create_settings(session)
                try:
                    await handle_event(session, event, settings=settings, telegram=self.telegram)
                except Exception:  # noqa: BLE001 - never crash the consumer loop
                    logger.exception("failed to handle event %s", event.event_id)
