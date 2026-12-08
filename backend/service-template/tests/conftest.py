import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.factory import create_app


@pytest.fixture
def client():
    app = create_app(Settings(service_name="test-service", database_url="sqlite://"))
    with TestClient(app) as test_client:
        yield test_client
