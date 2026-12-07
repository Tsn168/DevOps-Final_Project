"""HTTP client for the Market Data Service (timeout + retry, README §4.3)."""

import json
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_fixed

# Prices are stored in the same Numeric(24, 8) columns as money, so a mark price
# must be a finite, strictly positive number below 10^16. Anything else is a
# data error from Market Data and must degrade, never reach the ledger math.
MAX_PRICE = Decimal(10) ** 16


class MarketDataUnavailable(RuntimeError):
    """Market Data answered with an error, or could not be reached after retries."""


def market_symbol(symbol: str) -> str:
    """BTC/USDT -> BTCUSDT, so the ccxt symbol fits in a URL path."""
    return symbol.replace("/", "")


class MarketDataClient:
    """Mark-price reader. Only reads, so any transport error is safe to retry."""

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

    async def get_price(self, symbol: str, request_id: str | None = None) -> Decimal:
        headers = {"Accept": "application/json"}
        if request_id:
            headers["X-Request-ID"] = request_id
        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(self.attempts),
                wait=wait_fixed(0.2),
                retry=retry_if_exception_type(httpx.TransportError),
                reraise=True,
            ):
                with attempt:
                    data = await self._get(market_symbol(symbol), headers)
        except httpx.TransportError as exc:
            raise MarketDataUnavailable(f"GET /prices/{market_symbol(symbol)} failed: {exc}") from exc
        return _parse_price(data, symbol)

    async def _get(self, symbol: str, headers: dict[str, str]) -> Any:
        async with httpx.AsyncClient(
            base_url=self.base_url, timeout=self.timeout, transport=self.transport
        ) as client:
            response = await client.get(f"/prices/{symbol}", headers=headers)
        if response.status_code == 503:
            # Market Data has no cached price yet; the exchange may recover, so retry.
            raise httpx.ConnectError(f"GET /prices/{symbol} -> HTTP 503")
        if response.status_code >= 400:
            raise MarketDataUnavailable(f"GET /prices/{symbol} -> HTTP {response.status_code}")
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            # A proxy or gateway can answer 200 with an HTML error page.
            raise MarketDataUnavailable(f"GET /prices/{symbol} -> invalid JSON body") from exc


def _parse_price(data: Any, symbol: str) -> Decimal:
    try:
        price = Decimal(str(data["price"]))
    except (KeyError, TypeError, InvalidOperation) as exc:
        raise MarketDataUnavailable(f"unexpected /prices response for {symbol}: {data!r}") from exc
    if not price.is_finite():
        raise MarketDataUnavailable(f"non-finite price for {symbol}: {price!r}")
    if not price > 0:
        raise MarketDataUnavailable(f"non-positive price for {symbol}: {price!r}")
    if price >= MAX_PRICE:
        raise MarketDataUnavailable(f"out-of-range price for {symbol}: {price!r}")
    return price
