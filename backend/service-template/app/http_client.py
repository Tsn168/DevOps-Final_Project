from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    retry_never,
    stop_after_attempt,
    wait_exponential,
)

from app.logging_config import request_id_context


def _is_retryable(exc: BaseException) -> bool:
    return isinstance(exc, httpx.TransportError) or (
        isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code >= 500
    )


class ServiceHttpClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 5,
        retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.attempts = max(1, retries + 1)
        self.transport = transport

    async def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
    ) -> Any:
        method = method.upper()
        headers = {"Accept": "application/json"}
        request_id = request_id_context.get()
        if request_id != "-":
            headers["X-Request-ID"] = request_id

        async def send() -> Any:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                transport=self.transport,
            ) as client:
                response = await client.request(method, path, headers=headers, json=json_body)
            response.raise_for_status()
            return response.json()

        if method in {"GET", "HEAD", "OPTIONS"}:
            retry_policy = retry_if_exception(_is_retryable)
        else:
            retry_policy = retry_never

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(self.attempts),
            wait=wait_exponential(multiplier=0.1, min=0.1, max=1),
            retry=retry_policy,
            reraise=True,
        ):
            with attempt:
                return await send()
        raise RuntimeError("HTTP retry loop exited without a response")
