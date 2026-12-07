"""HTTP clients for the service-to-service calls (timeouts + retries, README §4.3)."""

from typing import Any, Protocol
from urllib.parse import quote

import httpx
from pydantic import ValidationError
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_fixed

from app.domain.engine import Candle


class UpstreamError(RuntimeError):
    """A dependency answered with an error, or could not be reached."""


class _RetryableUpstreamError(UpstreamError):
    """Transient failure (5xx / connection); safe to retry."""


class HttpJsonClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 5.0,
        retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.attempts = max(1, retries + 1)
        self.transport = transport

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        request_id: str | None = None,
    ) -> Any:
        headers = {"Accept": "application/json"}
        if request_id:
            headers["X-Request-ID"] = request_id

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(self.attempts),
                wait=wait_fixed(0.2),
                retry=retry_if_exception_type(
                    (httpx.TransportError, _RetryableUpstreamError, httpx.TimeoutException)
                ),
                reraise=True,
            ):
                with attempt:
                    return await self._send(method, path, params, json_body, headers)
        except httpx.TransportError as exc:
            raise UpstreamError(f"{method} {self.base_url}{path} failed: {exc}") from exc
        except _RetryableUpstreamError as exc:
            raise UpstreamError(str(exc)) from exc
        raise UpstreamError(f"{method} {self.base_url}{path} failed")  # pragma: no cover

    async def _send(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None,
        json_body: Any,
        headers: dict[str, str],
    ) -> Any:
        async with httpx.AsyncClient(
            base_url=self.base_url, timeout=self.timeout, transport=self.transport
        ) as client:
            response = await client.request(method, path, params=params, json=json_body, headers=headers)
        if response.status_code >= 500:
            raise _RetryableUpstreamError(f"{method} {path} -> HTTP {response.status_code}")
        if response.status_code >= 400:
            raise UpstreamError(f"{method} {path} -> HTTP {response.status_code}: {response.text[:200]}")
        return response.json()


class MarketDataSource(Protocol):
    async def get_candles(
        self, symbol: str, *, interval: str, limit: int, request_id: str | None = None
    ) -> list[Candle]: ...


class OrderPlacer(Protocol):
    async def place_order(self, order: dict[str, Any], *, request_id: str | None = None) -> Any: ...


class MarketDataClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 5.0,
        retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.http = HttpJsonClient(base_url, timeout=timeout, retries=retries, transport=transport)

    async def get_candles(
        self, symbol: str, *, interval: str, limit: int, request_id: str | None = None
    ) -> list[Candle]:
        body = await self.http.request(
            "GET",
            f"/candles/{quote(symbol, safe='')}",
            params={"interval": interval, "limit": limit},
            request_id=request_id,
        )
        try:
            return [Candle.model_validate(row) for row in body]
        except (ValidationError, TypeError) as exc:
            raise UpstreamError(f"Market Data returned invalid candles: {exc}") from exc


class TradingClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 5.0,
        retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.http = HttpJsonClient(base_url, timeout=timeout, retries=retries, transport=transport)

    async def place_order(self, order: dict[str, Any], *, request_id: str | None = None) -> Any:
        return await self.http.request("POST", "/orders", json_body=order, request_id=request_id)
