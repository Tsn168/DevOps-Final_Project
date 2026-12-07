from fastapi.testclient import TestClient

BUY = {"symbol": "BTC/USDT", "side": "BUY", "quantity": "1", "signal_id": "sig-1"}


def test_buy_is_filled_recorded_and_published(client, upstream, publisher):
    response = client.post("/orders", json=BUY, headers={"X-Request-ID": "req-1"})

    assert response.status_code == 201
    order = response.json()
    assert order["status"] == "FILLED"
    assert order["fill_price"] == "100.00000000"
    assert order["stop_loss_price"] == "95.00000000"  # default stop-loss 5 %
    assert upstream.trades == [
        {
            "order_id": order["id"],
            "symbol": "BTC/USDT",
            "side": "BUY",
            "quantity": "1",
            "price": "100.00000000",
            "fee": "0.00000000",
        }
    ]
    assert [e.event_type for e in publisher.events] == ["order.filled"]
    assert publisher.events[0].request_id == "req-1"


def test_request_id_and_symbol_are_forwarded(client, upstream):
    client.post("/orders", json=BUY, headers={"X-Request-ID": "req-7"})

    assert {c.headers.get("x-request-id") for c in upstream.calls} == {"req-7"}
    assert "/prices/BTC/USDT" in {c.url.path for c in upstream.calls}


def test_risk_rejection_is_stored_not_recorded(client, upstream, publisher):
    # 20 BTC at 100 = 2,000 USDT, more than 10 % of 10,000 equity
    response = client.post("/orders", json={**BUY, "quantity": "20"})

    assert response.status_code == 201
    assert response.json()["status"] == "REJECTED"
    assert response.json()["reject_reason"] == "MAX_POSITION_EXCEEDED"
    assert upstream.trades == []
    assert [e.event_type for e in publisher.events] == ["order.rejected"]


def test_sell_uses_position_from_portfolio(client, upstream):
    upstream.positions = [{"symbol": "BTC/USDT", "quantity": "0.5"}]

    too_much = client.post("/orders", json={**BUY, "side": "SELL", "quantity": "1"}).json()
    ok = client.post("/orders", json={**BUY, "side": "SELL", "quantity": "0.5"}).json()

    assert too_much["reject_reason"] == "INSUFFICIENT_POSITION"
    assert ok["status"] == "FILLED"
    assert ok["stop_loss_price"] is None


def test_market_data_down_rejects_safely(client, upstream):
    upstream.down = {"/prices/BTC/USDT"}

    order = client.post("/orders", json=BUY).json()

    assert order["status"] == "REJECTED"
    assert order["reject_reason"] == "DEPENDENCY_UNAVAILABLE"
    assert "market-data" in order["reject_detail"]
    assert sum(c.url.path == "/prices/BTC/USDT" for c in upstream.calls) == 3  # retried
    assert upstream.trades == []


def test_portfolio_5xx_is_retried_then_succeeds(client, upstream):
    upstream.failures = {"/balance": [503, 502]}

    assert client.post("/orders", json=BUY).json()["status"] == "FILLED"


def test_unexpected_portfolio_response_rejects(client, upstream):
    upstream.positions = [{"symbol": "BTC/USDT"}]  # no quantity

    order = client.post("/orders", json=BUY).json()

    assert order["reject_reason"] == "DEPENDENCY_UNAVAILABLE"


def test_failed_trade_recording_rejects_without_retrying_after_5xx(client, upstream):
    upstream.failures = {"/trades": [500]}

    order = client.post("/orders", json=BUY).json()

    assert order["status"] == "REJECTED"
    assert order["reject_detail"].startswith("fill not recorded")
    assert sum(c.url.path == "/trades" for c in upstream.calls) == 1


def test_trade_recording_retried_when_connection_refused(client, upstream):
    upstream.down = {"/trades"}

    order = client.post("/orders", json=BUY).json()

    assert order["reject_reason"] == "DEPENDENCY_UNAVAILABLE"
    assert sum(c.url.path == "/trades" for c in upstream.calls) == 3


def test_broken_publisher_does_not_fail_the_order(client, publisher):
    async def explode(event):
        raise RuntimeError("rabbitmq down")

    publisher.publish = explode

    response = client.post("/orders", json=BUY)

    assert response.status_code == 201
    assert response.json()["status"] == "FILLED"


def test_invalid_order_body_is_422(client):
    assert client.post("/orders", json={**BUY, "quantity": "-1"}).status_code == 422
    assert client.post("/orders", json={**BUY, "symbol": "btc"}).status_code == 422
    assert client.post("/orders", json={**BUY, "extra": 1}).status_code == 422


def test_list_and_get_orders(client):
    first = client.post("/orders", json=BUY).json()
    second = client.post("/orders", json={**BUY, "quantity": "20"}).json()

    assert [o["id"] for o in client.get("/orders").json()] == [second["id"], first["id"]]
    assert [o["id"] for o in client.get("/orders?status=FILLED").json()] == [first["id"]]
    assert client.get("/orders?symbol=ETH/USDT").json() == []
    assert len(client.get("/orders?limit=1").json()) == 1
    assert client.get("/orders?limit=0").status_code == 422
    assert client.get(f"/orders/{first['id']}").json() == first
    assert client.get("/orders/nope").status_code == 404


def test_risk_rules_get_and_put(client):
    assert client.get("/risk-rules").json() == {
        "max_position_pct": "10",
        "stop_loss_pct": "5",
        "max_open_orders": 5,
    }

    new = {"max_position_pct": "25", "stop_loss_pct": "2.5", "max_open_orders": 3}
    assert client.put("/risk-rules", json=new).json() == new
    assert client.get("/risk-rules").json() == new

    # 20 BTC at 100 = 2,000 USDT is now within 25 % of equity
    assert client.post("/orders", json={**BUY, "quantity": "20"}).json()["status"] == "FILLED"


def test_risk_rules_validation(client):
    assert (
        client.put(
            "/risk-rules", json={"max_position_pct": "0", "stop_loss_pct": "5", "max_open_orders": 5}
        ).status_code
        == 422
    )
    assert client.put("/risk-rules", json={"max_position_pct": "10"}).status_code == 422
    too_precise = {"max_position_pct": "10.12345", "stop_loss_pct": "5", "max_open_orders": 5}
    assert client.put("/risk-rules", json=too_precise).status_code == 422


def test_health_and_metrics(client):
    client.post("/orders", json=BUY)

    assert client.get("/health").json() == {"status": "ok"}
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert 'atb_orders_total{side="BUY",status="FILLED"}' in metrics.text
    assert "http_request_duration_seconds" in metrics.text


def test_health_503_when_database_down(client, app, monkeypatch):
    monkeypatch.setattr(app.state.service.orders, "ping", lambda: False)

    assert client.get("/health").status_code == 503


def test_request_id_generated_when_missing(client, upstream, publisher):
    response = client.post("/orders", json=BUY)

    request_id = response.headers["X-Request-ID"]
    assert request_id
    assert publisher.events[0].request_id == request_id
    assert {c.headers.get("x-request-id") for c in upstream.calls} == {request_id}


def test_lifespan_starts_and_closes_publisher(app, publisher):
    with TestClient(app):
        assert publisher.started
    assert publisher.closed
