"""API request / response models and the AMQP event bodies (docs/events/order-events.md)."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Events that can be subscribed to from the dashboard. "pipeline" and "test"
# always send; they are operational messages, not market events.
ALLOWED_EVENTS = {"order.filled", "order.rejected", "strategy.signal", "pipeline"}

DEFAULT_EVENTS = ["order.filled", "order.rejected", "strategy.signal"]

CHAT_ID_PATTERN = r"^(-?\d+|@[A-Za-z0-9_]{3,})$"


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    event: str
    message: str
    status: Literal["SENT", "FAILED"]
    created_at: datetime


class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    events: list[str]
    telegram_chat_id: str
    muted: bool


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[str] = Field(default_factory=list)
    telegram_chat_id: str
    muted: bool = False

    @field_validator("events")
    @classmethod
    def known_events_only(cls, value: list[str]) -> list[str]:
        unknown = set(value) - ALLOWED_EVENTS
        if unknown:
            raise ValueError(f"unknown events: {', '.join(sorted(unknown))}")
        return value

    @field_validator("telegram_chat_id")
    @classmethod
    def valid_chat_id(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(CHAT_ID_PATTERN, normalized):
            raise ValueError("telegram_chat_id must be a numeric chat ID or @channel")
        return normalized


class PipelineResult(BaseModel):
    """Body of POST /notifications/pipeline (called by Jenkins)."""

    model_config = ConfigDict(extra="forbid")

    job: str = Field(min_length=1, max_length=120)
    build: str = Field(min_length=1, max_length=64)
    status: str = Field(min_length=1, max_length=32)
    url: str | None = Field(default=None, max_length=500)


class HealthOut(BaseModel):
    status: str = "ok"
    service: str = "notification"


# --------------------------------------------------------------------------- #
# Incoming RabbitMQ events
# --------------------------------------------------------------------------- #


class OrderPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: str
    status: Literal["FILLED", "REJECTED"]
    fill_price: str | None = None
    fee: str | None = None
    notional: str | None = None
    stop_loss_price: str | None = None
    reject_reason: str | None = None
    reject_detail: str | None = None
    signal_id: str | None = None
    created_at: datetime


class SignalPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    strategy_id: str
    symbol: str
    signal: Literal["BUY", "SELL"]
    price: str
    indicators: dict[str, str] = Field(default_factory=dict)


class IncomingEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_id: str = Field(min_length=1, max_length=36)
    event_type: str
    version: int = 1
    occurred_at: datetime
    source: str | None = None
    request_id: str | None = None
    order: OrderPayload | None = None
    signal: SignalPayload | None = None
