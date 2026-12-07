"""Database access for notification history and settings."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Notification, NotificationSettings
from app.schemas import DEFAULT_EVENTS, SettingsUpdate

SETTINGS_ID = 1


def get_or_create_settings(session: Session) -> NotificationSettings:
    row = session.get(NotificationSettings, SETTINGS_ID)
    if row is None:
        row = NotificationSettings(
            id=SETTINGS_ID,
            events=list(DEFAULT_EVENTS),
            telegram_chat_id="",
            muted=False,
        )
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def update_settings(session: Session, body: SettingsUpdate) -> NotificationSettings:
    row = get_or_create_settings(session)
    row.events = list(body.events)
    row.telegram_chat_id = body.telegram_chat_id
    row.muted = body.muted
    session.commit()
    session.refresh(row)
    return row


def event_already_handled(session: Session, event_id: str) -> bool:
    return session.scalar(select(Notification.id).where(Notification.event_id == event_id)) is not None


def add_notification(
    session: Session,
    *,
    event: str,
    message: str,
    status: str,
    event_id: str | None = None,
    request_id: str | None = None,
) -> Notification:
    row = Notification(
        id=str(uuid.uuid4()),
        event_id=event_id,
        event=event,
        message=message,
        status=status,
        request_id=request_id,
        created_at=datetime.now(UTC),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def list_notifications(session: Session, limit: int = 100) -> list[Notification]:
    statement = select(Notification).order_by(Notification.created_at.desc()).limit(limit)
    return list(session.scalars(statement))
