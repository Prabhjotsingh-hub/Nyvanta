"""Unit tests for Settings validation and CORS/prefix hardening."""

import pytest
from app.core.config import Settings
from pydantic import ValidationError


def test_default_settings_are_valid() -> None:
    cfg = Settings(app_env="test")
    assert cfg.app_name == "NYVANTA"
    assert cfg.api_v1_prefix == "/api/v1"
    assert "*" not in cfg.cors_allowed_origins


def test_cors_wildcard_rejected() -> None:
    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(cors_allowed_origins=["*"])


def test_cors_comma_separated_parsing() -> None:
    cfg = Settings(cors_allowed_origins="http://localhost:3000, https://example.org ")  # type: ignore[arg-type]
    assert cfg.cors_allowed_origins == ["http://localhost:3000", "https://example.org"]


def test_cors_comma_separated_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    cfg = Settings(app_env="test")
    assert cfg.cors_allowed_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_api_prefix_must_start_with_slash() -> None:
    with pytest.raises(ValidationError, match="start with '/'"):
        Settings(api_v1_prefix="api/v1")


def test_api_prefix_strips_trailing_slash() -> None:
    cfg = Settings(api_v1_prefix="/api/v1/")
    assert cfg.api_v1_prefix == "/api/v1"
