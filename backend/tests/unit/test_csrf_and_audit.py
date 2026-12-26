"""Unit tests for CSRF checks and audit metadata sanitization."""

import pytest
from app.audit.service import _normalize_ip, _sanitize_details
from app.auth.csrf import enforce_cookie_csrf
from app.core.config import Settings
from app.core.exceptions import NyvantaError
from starlette.requests import Request


def _make_request(*, headers: dict[str, str], cookies: dict[str, str]) -> Request:
    raw_headers = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
        raw_headers.append((b"cookie", cookie_str.encode()))
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/refresh",
        "headers": raw_headers,
    }
    return Request(scope)


def test_csrf_passes_with_allowed_origin_and_matching_token() -> None:
    cfg = Settings(app_env="test", cors_allowed_origins=["http://localhost:3000"])
    req = _make_request(
        headers={"origin": "http://localhost:3000", "x-csrf-token": "abc123"},
        cookies={"nyvanta_csrf_token": "abc123"},
    )
    enforce_cookie_csrf(req, cfg)


def test_csrf_blocks_disallowed_origin() -> None:
    cfg = Settings(app_env="test", cors_allowed_origins=["http://localhost:3000"])
    req = _make_request(
        headers={"origin": "https://evil.example", "x-csrf-token": "abc123"},
        cookies={"nyvanta_csrf_token": "abc123"},
    )
    with pytest.raises(NyvantaError) as exc:
        enforce_cookie_csrf(req, cfg)
    assert exc.value.status_code == 403


def test_csrf_blocks_mismatched_double_submit_token() -> None:
    cfg = Settings(app_env="test", cors_allowed_origins=["http://localhost:3000"])
    req = _make_request(
        headers={"origin": "http://localhost:3000", "x-csrf-token": "wrong"},
        cookies={"nyvanta_csrf_token": "expected"},
    )
    with pytest.raises(NyvantaError) as exc:
        enforce_cookie_csrf(req, cfg)
    assert exc.value.status_code == 403


def test_audit_details_redacts_nested_secrets() -> None:
    sanitized = _sanitize_details(
        {
            "assigned_role": "student",
            "password": "secret-value",
            "nested": {
                "refresh_token": "raw-refresh",
                "note": "safe",
            },
            "items": [{"api_key": "sk-123", "ok": True}],
            "matrix": [[{"password": "DEEP"}]],
            "tup": ({"token": "TUPLE_SECRET"}, "keep"),
        }
    )
    assert sanitized["assigned_role"] == "student"
    assert sanitized["password"] == "[REDACTED]"
    assert sanitized["nested"]["refresh_token"] == "[REDACTED]"
    assert sanitized["nested"]["note"] == "safe"
    assert sanitized["items"][0]["api_key"] == "[REDACTED]"
    assert sanitized["items"][0]["ok"] is True
    assert sanitized["matrix"][0][0]["password"] == "[REDACTED]"
    assert sanitized["tup"][0]["token"] == "[REDACTED]"
    assert sanitized["tup"][1] == "keep"


def test_structlog_redacts_nested_structures() -> None:
    from app.core.logging import redact_sensitive_fields

    event = {"nested": {"password": "LEAK", "ok": 1}, "list": [[{"raw_refresh_token": "TOK"}]]}
    out = redact_sensitive_fields(None, "info", event)
    assert out["nested"]["password"] == "[REDACTED]"
    assert out["nested"]["ok"] == 1
    assert out["list"][0][0]["raw_refresh_token"] == "[REDACTED]"


def test_normalize_ip() -> None:
    assert _normalize_ip("127.0.0.1") == "127.0.0.1"
    assert _normalize_ip("fe80::1%eth0") is None
    assert _normalize_ip("not-an-ip") is None
    assert _normalize_ip(None) is None
