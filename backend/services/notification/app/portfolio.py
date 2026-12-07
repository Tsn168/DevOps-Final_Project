"""Client for the Portfolio Service, used by the daily PnL summary."""

from typing import Any, Protocol

import httpx
from pydantic import BaseModel, ConfigDict
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_fixed


class PortfolioError(RuntimeError):
    """The Portfolio Service answered with an error or could not be reached."""


class PerformanceSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    equity: str | None = None
    realized_pnl: str | None = None
    unrealized_pnl: str | None = None
    win_rate: float | None = None


class PerformanceSource(Protocol):
    async def get_performance(self) -> PerformanceSummary: ...


class PortfolioClient:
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
        self.transport = transport
        self.attempts = max(1, retries + 1)

    async def get_performance(self) -> PerformanceSummary:
        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(self.attempts),
                wait=wait_fixed(0.2),
                retry=retry_if_exception_type(httpx.TransportError),
                reraise=True,
            ):
                with attempt:
                    body = await self._get()
                    return PerformanceSummary.model_validate(body)
        except httpx.TransportError as exc:
            raise PortfolioError(f"portfolio unreachable: {exc}") from exc
        raise PortfolioError("portfolio request failed")  # pragma: no cover

    async def _get(self) -> Any:
        async with httpx.AsyncClient(
            base_url=self.base_url, timeout=self.timeout, transport=self.transport
        ) as client:
            response = await client.get("/performance")
        if response.status_code >= 500:
            raise httpx.ConnectError(f"HTTP {response.status_code}")  # retried by tenacity
        if response.status_code >= 400:
            raise PortfolioError(f"GET /performance -> HTTP {response.status_code}")
        return response.json()
