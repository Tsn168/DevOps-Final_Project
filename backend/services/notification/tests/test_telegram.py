import asyncio

import httpx
import pytest

from app.telegram import HttpTelegramSender, TelegramError


def run(coro):
    return asyncio.run(coro)


def test_missing_token_is_a_clear_error():
    sender = HttpTelegramSender("")
    with pytest.raises(TelegramError, match="TELEGRAM_BOT_TOKEN"):
        run(sender.send("-100123", "hi"))


def test_empty_chat_id_is_a_clear_error():
    sender = HttpTelegramSender("token")
    with pytest.raises(TelegramError, match="telegram_chat_id"):
        run(sender.send("", "hi"))


def test_sends_a_message_to_the_bot_endpoint():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True, "result": {}})

    sender = HttpTelegramSender("secret-token", transport=httpx.MockTransport(handler))
    run(sender.send("-100123", "hello"))

    assert seen[0].url.path == "/botsecret-token/sendMessage"
    assert b'"chat_id":"-100123"' in seen[0].content
    assert b'"text":"hello"' in seen[0].content


def test_bot_api_error_becomes_telegram_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"ok": False, "description": "chat not found"})

    sender = HttpTelegramSender("token", transport=httpx.MockTransport(handler))
    with pytest.raises(TelegramError, match="HTTP 400"):
        run(sender.send("-100123", "hi"))


def test_network_failure_becomes_telegram_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    sender = HttpTelegramSender("token", transport=httpx.MockTransport(handler))
    with pytest.raises(TelegramError, match="request failed"):
        run(sender.send("-100123", "hi"))
