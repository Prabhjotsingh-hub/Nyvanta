"""CSRF defenses for cookie-authenticated endpoints (Origin allowlist + double-submit token)."""

from urllib.parse import urlsplit

from fastapi import Request, status

from app.auth.security import constant_time_equals
from app.core.config import Settings
from app.core.exceptions import NyvantaError


def _normalize_origin(raw_url: str) -> str | None:
    parsed = urlsplit(raw_url.strip())
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def verify_origin_allowed(request: Request, settings: Settings) -> None:
    """Validate Origin (or fallback Referer) against the explicit CORS allowlist."""
    allowed = {_normalize_origin(o) for o in settings.cors_allowed_origins}
    origin_header = request.headers.get("origin")
    referer_header = request.headers.get("referer")

    candidate: str | None = None
    if origin_header:
        candidate = _normalize_origin(origin_header)
    elif referer_header:
        candidate = _normalize_origin(referer_header)

    if candidate is None or candidate not in allowed:
        raise NyvantaError(
            code="FORBIDDEN",
            message="Request origin is not permitted.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def verify_csrf_double_submit(request: Request, settings: Settings) -> None:
    """Verify X-CSRF-Token header matches the nyvanta_csrf_token cookie."""
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get("x-csrf-token")

    if not cookie_token or not header_token or not constant_time_equals(cookie_token, header_token):
        raise NyvantaError(
            code="FORBIDDEN",
            message="CSRF validation failed.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def enforce_cookie_csrf(request: Request, settings: Settings) -> None:
    """Apply both Origin allowlist validation and double-submit CSRF token check."""
    verify_origin_allowed(request, settings)
    verify_csrf_double_submit(request, settings)
