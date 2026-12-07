"""Telegram Bot API sender. The token is read from the environment, never logged."""

from typing import Protocol

import httpx


class TelegramError(RuntimeError):
    """Sending failed (no token, network error, or the Bot API said no)."""


class TelegramSender(Protocol):
    async def send(self, chat_id: str, text: str) -> None: ...


class HttpTelegramSender:
    def __init__(
        self,
        token: str,
        *,
        api_base: str = "https://api.telegram.org",
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.token = token
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    async def send(self, chat_id: str, text: str) -> None:
        if not self.token:
            raise TelegramError("TELEGRAM_BOT_TOKEN is not configured")
        if not chat_id:
            raise TelegramError("telegram_chat_id is not configured")
        async with httpx.AsyncClient(
            base_url=self.api_base, timeout=self.timeout, transport=self.transport
        ) as client:
            try:
                response = await client.post(
                    f"/bot{self.token}/sendMessage",
                    json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
                )
            except httpx.HTTPError as exc:
                raise TelegramError(f"Telegram request failed: {exc}") from exc
        if response.status_code >= 400:
            raise TelegramError(f"Telegram API -> HTTP {response.status_code}: {response.text[:200]}")
