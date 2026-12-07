from app.config import Settings
from app.schemas import DEFAULT_EVENTS
from tests.conftest import FakeTelegram, make_client

CHAT = "-1001234567890"


def settings_body(**overrides):
    body = {
        "events": ["order.filled", "order.rejected"],
        "telegram_chat_id": CHAT,
        "muted": False,
    }
    body.update(overrides)
    return body


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "service": "notification"}


def test_default_settings(client):
    body = client.get("/settings").json()
    assert body == {"events": DEFAULT_EVENTS, "telegram_chat_id": "", "muted": False}


def test_update_settings(client):
    response = client.put("/settings", json=settings_body(muted=True))
    assert response.status_code == 200
    assert response.json() == settings_body(muted=True)
    assert client.get("/settings").json()["muted"] is True


def test_update_settings_rejects_unknown_events(client):
    response = client.put("/settings", json=settings_body(events=["order.filled", "surprise"]))
    assert response.status_code == 422
    assert "unknown events" in str(response.json()["detail"])


def test_update_settings_rejects_bad_chat_id(client):
    response = client.put("/settings", json=settings_body(telegram_chat_id="not a chat"))
    assert response.status_code == 422


def test_test_message_requires_a_configured_chat(client):
    response = client.post("/notifications/test")
    assert response.status_code == 422
    assert "telegram_chat_id" in response.json()["detail"]


def test_test_message_is_sent_and_stored(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        client.put("/settings", json=settings_body())
        response = client.post("/notifications/test", headers={"X-Request-ID": "req-42"})

        assert response.status_code == 200
        body = response.json()
        assert body["event"] == "test"
        assert body["status"] == "SENT"
        assert telegram.sent == [(CHAT, "🔔 Test message from the Autonomous Trading Bot.")]
        assert response.headers["X-Request-ID"] == "req-42"

        history = client.get("/notifications").json()
        assert [n["event"] for n in history] == ["test"]


def test_test_message_failure_returns_502_but_is_recorded(settings: Settings):
    with make_client(settings, telegram=FakeTelegram(fail=True)) as (client, telegram, _):
        client.put("/settings", json=settings_body())
        response = client.post("/notifications/test")

        assert response.status_code == 502
        history = client.get("/notifications").json()
        assert history[0]["status"] == "FAILED"


def test_pipeline_message_always_sends(settings: Settings):
    with make_client(settings) as (client, telegram, _):
        client.put("/settings", json=settings_body(events=[], muted=True))
        response = client.post(
            "/notifications/pipeline",
            json={"job": "atb-main", "build": "12", "status": "success", "url": "https://ci/12"},
        )

        assert response.status_code == 200
        assert telegram.sent == [(CHAT, "✅ Pipeline atb-main #12 success — https://ci/12")]


def test_pipeline_failure_returns_502(settings: Settings):
    with make_client(settings, telegram=FakeTelegram(fail=True)) as (client, _, _):
        client.put("/settings", json=settings_body())
        response = client.post(
            "/notifications/pipeline", json={"job": "atb", "build": "1", "status": "failure"}
        )
        assert response.status_code == 502


def test_pipeline_validates_its_body(client):
    assert client.post("/notifications/pipeline", json={"job": ""}).status_code == 422


def test_notifications_pagination_parameter(client):
    assert client.get("/notifications", params={"limit": 5}).json() == []
    assert client.get("/notifications", params={"limit": 0}).status_code == 422


def test_metrics_expose_notification_counters(settings: Settings):
    with make_client(settings) as (client, _, _):
        client.put("/settings", json=settings_body())
        client.post("/notifications/test")
        body = client.get("/metrics").text
        assert "atb_notifications_sent_total" in body
        assert 'status="SENT"' in body
