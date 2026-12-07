"""HTTP clients for Market Data and Portfolio, with timeout + retry.

The response shapes parsed here are assumptions until the API contract session
(see the bottom of docs/api/trading.openapi.yaml). All parsing lives in this
file, so a contract change only touches this file.
"""

import asyncio
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.domain.models import AccountSnapshot, OrderResult


class DependencyUnavailable(Exception):
    """A downstream service failed after retries, or answered with something we can't use."""

    def __init__(self, service: str, detail: str):
        super().__init__(f"{service}: {detail}")
        self.service = service


class _ServerError(Exception):
    """5xx answer; worth retrying for reads."""


# Reads are safe to repeat on any network error or 5xx.
RETRY_READ: tuple[type[Exception], ...] = (httpx.TransportError, _ServerError)
# Writes are only repeated when the request never reached the server, so a trade is never recorded twice.
RETRY_WRITE: tuple[type[Exception], ...] = (httpx.ConnectError, httpx.ConnectTimeout)


class ServiceClient:
    def __init__(self, name: str, http: httpx.AsyncClient, retries: int, retry_wait_s: float = 0.2):
        self.name = name
        self.http = http
        self.retries = retries
        self.retry_wait_s = retry_wait_s

    async def _request(
        self,
        method: str,
        path: str,
        *,
        request_id: str | None,
        retry_on: Sequence[type[Exception]],
        json: Any = None,
    ) -> Any:
        headers = {"X-Request-ID": request_id} if request_id else {}
        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(self.retries),
                wait=wait_exponential(multiplier=self.retry_wait_s, max=2),
                retry=retry_if_exception_type(tuple(retry_on)),
                reraise=True,
            ):
                with attempt:
                    response = await self.http.request(method, path, headers=headers, json=json)
                    if response.status_code >= 500:
                        raise _ServerError(f"HTTP {response.status_code}")
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, _ServerError, ValueError) as exc:
            raise DependencyUnavailable(self.name, f"{method} {path} failed: {exc!r}") from exc


def _decimal(value: Any) -> Decimal:
    # str() first so a JSON float like 0.1 doesn't become 0.1000000000000000055...
    return Decimal(str(value))


def market_symbol(symbol: str) -> str:
    """BTC/USDT -> BTCUSDT, so the symbol fits in a URL path."""
    return symbol.replace("/", "")


class MarketDataClient(ServiceClient):
    async def get_price(self, symbol: str, request_id: str | None = None) -> Decimal:
        # Assumed: GET /prices/BTCUSDT -> {"symbol": "BTC/USDT", "price": "97250.5", "timestamp": ...}
        data = await self._request(
            "GET", f"/prices/{market_symbol(symbol)}", request_id=request_id, retry_on=RETRY_READ
        )
        try:
            return _decimal(data["price"])
        except (KeyError, TypeError, InvalidOperation) as exc:
            raise DependencyUnavailable(self.name, f"unexpected /prices response: {data!r}") from exc


class PortfolioClient(ServiceClient):
    async def get_account(self, symbol: str, request_id: str | None = None) -> AccountSnapshot:
        # Assumed: GET /balance     -> {"cash": "9500.0", ...}
        #          GET /positions   -> [{"symbol": "BTC/USDT", "quantity": "0.01", ...}, ...]
        #          GET /performance -> {"equity": "10012.5", ...}
        balance, positions, performance = await asyncio.gather(
            self._request("GET", "/balance", request_id=request_id, retry_on=RETRY_READ),
            self._request("GET", "/positions", request_id=request_id, retry_on=RETRY_READ),
            self._request("GET", "/performance", request_id=request_id, retry_on=RETRY_READ),
        )
        try:
            held = {p["symbol"]: _decimal(p["quantity"]) for p in positions}
            return AccountSnapshot(
                cash=_decimal(balance["cash"]),
                equity=_decimal(performance["equity"]),
                open_positions=sum(1 for qty in held.values() if qty > 0),
                position_quantity=held.get(symbol, Decimal(0)),
            )
        except (KeyError, TypeError, InvalidOperation) as exc:
            raise DependencyUnavailable(self.name, f"unexpected account response: {exc!r}") from exc

    async def record_trade(self, order: OrderResult, request_id: str | None = None) -> None:
        # order_id lets Portfolio ignore a duplicate if it ever receives the same trade twice.
        body = {
            "order_id": order.id,
            "symbol": order.symbol,
            "side": order.side,
            # :f avoids scientific notation, e.g. a zero fee is "0.00000000" not "0E-8"
            "quantity": f"{order.quantity:f}",
            "price": f"{order.fill_price:f}",
            "fee": f"{order.fee:f}",
        }
        await self._request("POST", "/trades", request_id=request_id, retry_on=RETRY_WRITE, json=body)
