"""Strategy -> Market Data (caller's owner: Somnang, README §7).

Checks the real HTTP contract between the two services: the candle route (with
a slash in the symbol), the JSON shape, and that a strategy run consumes those
candles and produces the expected crossover signal.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

FAKE_CLOSES = [100.0] * 25 + [110.0]


def test_candle_route_accepts_a_symbol_containing_a_slash(market_data: str) -> None:
    response = httpx.get(
        f"{market_data}/candles/BTC%2FUSDT", params={"interval": "1m", "limit": 50}, timeout=10
    )
    assert response.status_code == 200, response.text
    candles = response.json()
    assert len(candles) == len(FAKE_CLOSES)
    assert float(candles[-1]["close"]) == FAKE_CLOSES[-1]


def test_candles_are_ordered_oldest_first_with_the_full_ohlcv_shape(market_data: str) -> None:
    candles = httpx.get(
        f"{market_data}/candles/BTC/USDT", params={"interval": "1m", "limit": 50}, timeout=10
    ).json()
    assert [float(c["close"]) for c in candles] == FAKE_CLOSES

    first = candles[0]
    for field in ("timestamp", "open", "high", "low", "close", "volume"):
        assert field in first
    datetime.fromisoformat(first["timestamp"]).astimezone(UTC)


def test_unknown_symbol_and_bad_interval_are_rejected(market_data: str) -> None:
    assert httpx.get(f"{market_data}/candles/DOGE/USDT", timeout=10).status_code == 404
    assert (
        httpx.get(f"{market_data}/candles/BTC/USDT", params={"interval": "7m"}, timeout=10).status_code == 422
    )


def test_strategy_run_consumes_market_data_and_emits_buy(market_data: str, strategy: str) -> None:
    response = httpx.post(f"{strategy}/strategies/sma-btc/run", timeout=30)

    assert response.status_code == 200, response.text
    signal = response.json()
    assert signal["signal"] == "BUY"
    assert float(signal["price"]) == FAKE_CLOSES[-1]
    assert float(signal["indicators"]["sma_fast"]) > float(signal["indicators"]["sma_slow"])

    stored = httpx.get(f"{strategy}/signals", params={"symbol": "BTC/USDT"}, timeout=10).json()
    assert any(s["id"] == signal["id"] for s in stored)
