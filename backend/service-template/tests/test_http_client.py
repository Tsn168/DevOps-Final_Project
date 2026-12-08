import asyncio

import httpx

from app.http_client import ServiceHttpClient
from app.logging_config import request_id_context


def test_get_retries_server_error_and_forwards_request_id():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"result": "ok"})

    async def run():
        token = request_id_context.set("forward-me")
        try:
            client = ServiceHttpClient(
                "https://dependency.example",
                retries=1,
                transport=httpx.MockTransport(handler),
            )
            return await client.request_json("GET", "/resource")
        finally:
            request_id_context.reset(token)

    assert asyncio.run(run()) == {"result": "ok"}
    assert len(calls) == 2
    assert all(call.headers["X-Request-ID"] == "forward-me" for call in calls)


def test_post_is_not_retried_on_server_error():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(503)

    async def run():
        client = ServiceHttpClient(
            "https://dependency.example",
            retries=3,
            transport=httpx.MockTransport(handler),
        )
        try:
            await client.request_json("POST", "/resource", json_body={"value": 1})
        except httpx.HTTPStatusError:
            return
        raise AssertionError("503 response should raise")

    asyncio.run(run())
    assert len(calls) == 1
