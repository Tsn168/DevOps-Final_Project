"""ASGI entrypoint: `uvicorn app.main:app`."""

from app.config import Settings
from app.factory import create_app
from app.logging import configure_logging

settings = Settings()
configure_logging(settings.service_name, settings.log_level)
app = create_app(settings)
