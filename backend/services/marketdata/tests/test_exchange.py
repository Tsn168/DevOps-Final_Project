import pytest

from app.config import Settings
from app.main import create_binance_exchange


@pytest.mark.asyncio
async def test_binance_exchange_uses_configured_public_api_url():
    exchange = create_binance_exchange(Settings(binance_api_url="https://data-api.binance.vision/api/v3/"))
    try:
        assert exchange.urls["api"]["public"] == "https://data-api.binance.vision/api/v3"
    finally:
        await exchange.close()
