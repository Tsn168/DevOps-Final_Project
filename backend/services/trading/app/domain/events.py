"""RabbitMQ order events consumed by the Notification Service.

Message format: docs/events/order-events.md (draft, to be agreed with Somnang).
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.domain.models import OrderResult, OrderStatus

EXCHANGE = "atb.events"  # topic exchange shared with the Strategy Service
EVENT_VERSION = 1

EventType = Literal["order.filled", "order.rejected"]


class OrderEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: EventType
    version: int = EVENT_VERSION
    occurred_at: datetime
    source: Literal["trading"] = "trading"
    request_id: str | None = None
    order: OrderResult


def build_order_event(order: OrderResult, request_id: str | None = None) -> OrderEvent:
    event_type: EventType = "order.filled" if order.status is OrderStatus.FILLED else "order.rejected"
    return OrderEvent(event_type=event_type, occurred_at=order.created_at, request_id=request_id, order=order)


def to_message(event: OrderEvent) -> tuple[str, bytes]:
    """Returns (routing_key, JSON body). Decimals are serialised as strings."""
    return event.event_type, event.model_dump_json().encode()
