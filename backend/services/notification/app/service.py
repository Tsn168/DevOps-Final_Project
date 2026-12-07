"""Notification rules: who gets told what, deduplication, history and metrics."""

import logging

from sqlalchemy.orm import Session

from app.metrics import notifications_total
from app.models import Notification, NotificationSettings
from app.portfolio import PerformanceSource, PortfolioError
from app.repository import (
    add_notification,
    event_already_handled,
)
from app.schemas import IncomingEvent, PipelineResult
from app.telegram import TelegramError, TelegramSender
from app.templates import (
    TEST_MESSAGE,
    daily_summary_message,
    event_message,
    pipeline_message,
)

logger = logging.getLogger(__name__)


class ChatNotConfiguredError(RuntimeError):
    """No Telegram chat ID is saved yet."""


class DeliveryFailedError(RuntimeError):
    """The message was recorded as FAILED, but the API should report an error."""

    def __init__(self, notification: Notification) -> None:
        super().__init__("Telegram delivery failed")
        self.notification = notification


async def _deliver(
    session: Session,
    settings: NotificationSettings,
    *,
    event: str,
    message: str,
    telegram: TelegramSender,
    event_id: str | None = None,
    request_id: str | None = None,
) -> Notification:
    status = "SENT"
    try:
        await telegram.send(settings.telegram_chat_id, message)
    except TelegramError as exc:
        status = "FAILED"
        logger.warning("telegram delivery failed: %s", exc)

    row = add_notification(
        session,
        event=event,
        message=message,
        status=status,
        event_id=event_id,
        request_id=request_id,
    )
    notifications_total.labels(status=status).inc()
    return row


def _require_chat(settings: NotificationSettings) -> None:
    if not settings.telegram_chat_id:
        raise ChatNotConfiguredError("telegram_chat_id is not configured")


async def handle_event(
    session: Session,
    event: IncomingEvent,
    *,
    settings: NotificationSettings,
    telegram: TelegramSender,
) -> Notification | None:
    """Consume one AMQP event. Returns the stored notification, or None when skipped."""
    if event_already_handled(session, event.event_id):
        logger.info("dropping duplicate event %s", event.event_id)
        return None
    if settings.muted:
        logger.info("notifications muted; skipping %s", event.event_type)
        return None
    if event.event_type not in settings.events:
        logger.info("event %s is not subscribed", event.event_type)
        return None
    if not settings.telegram_chat_id:
        logger.warning("no telegram_chat_id; skipping %s", event.event_type)
        return None

    try:
        message = event_message(event)
    except ValueError as exc:
        logger.warning("cannot format %s: %s", event.event_type, exc)
        return None

    return await _deliver(
        session,
        settings,
        event=event.event_type,
        message=message,
        telegram=telegram,
        event_id=event.event_id,
        request_id=event.request_id,
    )


async def send_test(
    session: Session,
    *,
    settings: NotificationSettings,
    telegram: TelegramSender,
) -> Notification:
    _require_chat(settings)
    row = await _deliver(session, settings, event="test", message=TEST_MESSAGE, telegram=telegram)
    if row.status == "FAILED":
        raise DeliveryFailedError(row)
    return row


async def send_pipeline(
    session: Session,
    result: PipelineResult,
    *,
    settings: NotificationSettings,
    telegram: TelegramSender,
) -> Notification:
    """Jenkins build result: always sent, independent of mute/subscriptions."""
    _require_chat(settings)
    row = await _deliver(
        session,
        settings,
        event="pipeline",
        message=pipeline_message(result),
        telegram=telegram,
    )
    if row.status == "FAILED":
        raise DeliveryFailedError(row)
    return row


async def send_daily_summary(
    session: Session,
    *,
    settings: NotificationSettings,
    portfolio: PerformanceSource,
    telegram: TelegramSender,
) -> Notification | None:
    if settings.muted or not settings.telegram_chat_id:
        return None
    try:
        performance = await portfolio.get_performance()
    except PortfolioError as exc:
        logger.warning("daily summary skipped: %s", exc)
        return None
    return await _deliver(
        session,
        settings,
        event="daily.summary",
        message=daily_summary_message(performance),
        telegram=telegram,
    )
