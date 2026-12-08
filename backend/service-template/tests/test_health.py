import json
import logging

from app.logging_config import JsonFormatter, request_id_context


def test_health_returns_service_and_request_id(client):
    response = client.get("/health", headers={"X-Request-ID": "test-request-123"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "test-service"}
    assert response.headers["X-Request-ID"] == "test-request-123"


def test_health_generates_request_id_when_missing(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"]


def test_metrics_endpoint_is_available(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    assert "http_requests_total" in response.text


def test_json_logs_include_service_and_request_id():
    token = request_id_context.set("trace-456")
    try:
        record = logging.LogRecord("test", logging.INFO, "", 0, "request done", (), None)
        payload = json.loads(JsonFormatter("test-service").format(record))
    finally:
        request_id_context.reset(token)

    assert payload["service"] == "test-service"
    assert payload["request_id"] == "trace-456"
    assert payload["message"] == "request done"
