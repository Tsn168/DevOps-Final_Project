import json

from app.clients import UpstreamError
from app.config import Settings
from tests.conftest import BUY_CANDLES, HOLD_CANDLES, candles_from, make_client


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "strategy"}


def test_default_strategy_is_seeded(client):
    response = client.get("/strategies")
    assert response.status_code == 200
    [strategy] = response.json()
    assert strategy["id"] == "sma-btc"
    assert strategy["symbol"] == "BTC/USDT"
    assert strategy["enabled"] is True
    assert strategy["params"]["sma_fast"] == 9
    assert strategy["params"]["sma_slow"] == 21


def test_update_strategy_settings(client):
    response = client.put(
        "/strategies/sma-btc",
        json={"symbol": "eth/usdt", "enabled": False, "params": {"sma_fast": 12, "sma_slow": 26}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["symbol"] == "ETH/USDT"
    assert body["enabled"] is False
    assert body["params"]["sma_fast"] == 12
    assert body["params"]["trade_quantity"] == "0.01"  # untouched extras survive


def test_update_rejects_invalid_params(client):
    response = client.put("/strategies/sma-btc", json={"params": {"sma_fast": 30, "sma_slow": 21}})
    assert response.status_code == 422
    assert "greater than" in response.json()["detail"]


def test_update_unknown_strategy_is_404(client):
    assert client.put("/strategies/nope", json={"enabled": False}).status_code == 404


def test_run_strategy_places_an_order_and_publishes(settings: Settings):
    with make_client(settings) as (client, market, trading, publisher):
        response = client.post("/strategies/sma-btc/run", headers={"X-Request-ID": "req-123"})

        assert response.status_code == 200
        signal = response.json()
        assert signal["signal"] == "BUY"
        assert float(signal["price"]) == 110
        assert float(signal["indicators"]["sma_fast"]) > float(signal["indicators"]["sma_slow"])

        assert trading.orders == [
            {
                "symbol": "BTC/USDT",
                "side": "BUY",
                "quantity": "0.01",
                "signal_id": signal["id"],
            }
        ]
        [event] = publisher.published
        assert event[0] == "strategy.signal"
        assert json.loads(event[1])["signal"]["id"] == signal["id"]
        assert market.calls[0]["request_id"] == "req-123"
        assert response.headers["X-Request-ID"] == "req-123"


def test_run_hold_does_not_trade(settings: Settings):
    with make_client(settings, candles=HOLD_CANDLES) as (client, _, trading, publisher):
        response = client.post("/strategies/sma-btc/run")
        assert response.status_code == 200
        assert response.json()["signal"] == "HOLD"
        assert trading.orders == []
        assert publisher.published == []


def test_run_survives_trading_outage(settings: Settings):
    with make_client(settings, trading_error=UpstreamError("trading down")) as (
        client,
        _,
        _,
        publisher,
    ):
        response = client.post("/strategies/sma-btc/run")
        assert response.status_code == 200
        assert len(publisher.published) == 1  # the signal is still recorded and published


def test_run_returns_503_when_market_data_is_down(settings: Settings):
    with make_client(settings, market_error=UpstreamError("market down")) as (client, _, _, _):
        response = client.post("/strategies/sma-btc/run")
        assert response.status_code == 503
        assert response.json()["detail"].startswith("Market Data unavailable")


def test_run_returns_502_when_not_enough_candles(settings: Settings):
    with make_client(settings, candles=candles_from([100] * 5)) as (client, _, _, _):
        response = client.post("/strategies/sma-btc/run")
        assert response.status_code == 502


def test_signals_can_be_filtered_by_symbol(settings: Settings):
    with make_client(settings) as (client, _, _, _):
        client.post("/strategies/sma-btc/run")

        assert len(client.get("/signals").json()) == 1
        assert len(client.get("/signals", params={"symbol": "BTC/USDT"}).json()) == 1
        assert client.get("/signals", params={"symbol": "ETH/USDT"}).json() == []


def test_metrics_endpoint_exposes_business_metrics(settings: Settings):
    with make_client(settings) as (client, _, _, _):
        client.post("/strategies/sma-btc/run")
        body = client.get("/metrics").text
        assert "atb_signals_total" in body
        assert 'signal="BUY"' in body


def test_candles_limit_covers_the_slow_period(settings: Settings):
    with make_client(settings, candles=BUY_CANDLES) as (client, market, _, _):
        client.post("/strategies/sma-btc/run")
        assert market.calls[0]["limit"] >= 23
        assert market.calls[0]["interval"] == "1m"
