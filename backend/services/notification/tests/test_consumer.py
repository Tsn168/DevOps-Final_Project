import asyncio
import json

from app.config import Settings
from app.consumer import EventConsumer
from tests.conftest import make_client, order_event

CHAT = "-1001234567890"


class FakeMessage:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def process(self, requeue: bool = False):
        class _Context:
            async def __aenter__(self):
                return None

            async def __aexit__(self, *args):
                return False

        return _Context()


def run(coro):
    return asyncio.run(coro)


def make_consumer(client, settings: Settings, telegram) -> EventConsumer:
    return EventConsumer(settings, client.app.state.session_factory, telegram)


def test_message_is_consumed_and_sent(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        client.put(
            "/settings",
            json={
                "events": ["order.filled", "order.rejected", "strategy.signal"],
                "telegram_chat_id": CHAT,
                "muted": False,
            },
        )
        consumer = make_consumer(client, settings, telegram)

        run(consumer._on_message(FakeMessage(json.dumps(order_event()).encode())))

        assert telegram.sent == [(CHAT, "🟢 BUY 0.01 BTC/USDT @ 97,250.00 (fee 0.97)")]
        assert len(client.get("/notifications").json()) == 1


def test_malformed_message_is_dropped(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        consumer = make_consumer(client, settings, telegram)
        run(consumer._on_message(FakeMessage(b"not json")))
        assert telegram.sent == []


def test_handler_errors_do_not_escape(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        client.put(
            "/settings",
            json={
                "events": ["order.filled"],
                "telegram_chat_id": CHAT,
                "muted": False,
            },
        )
        # A payload the templates cannot format (unknown side is a validation
        # error, so use a well-formed event with a missing order body).
        broken = order_event()
        broken["order"] = None
        consumer = make_consumer(client, settings, telegram)

        run(consumer._on_message(FakeMessage(json.dumps(broken).encode())))

        assert telegram.sent == []
        assert client.get("/notifications").json() == []
