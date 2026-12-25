"""Shared pytest fixtures."""

from collections.abc import AsyncIterator

import pytest
from app.core.config import Settings
from app.main import create_app
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def test_settings() -> Settings:
    """Isolated deterministic settings for unit tests."""
    return Settings(
        app_env="test",
        debug=False,
        log_level="WARNING",
        cors_allowed_origins=["http://localhost:3000"],
    )


@pytest.fixture
async def async_client(test_settings: Settings) -> AsyncIterator[AsyncClient]:
    """Async HTTPX client mounted directly on the FastAPI app (no network)."""
    app = create_app(test_settings)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
