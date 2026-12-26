"""Structured JSON logging with recursive sensitive-field redaction."""

import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog

REDACTED_VALUE = "[REDACTED]"
SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "password",
        "current_password",
        "new_password",
        "password_hash",
        "token",
        "auth_token",
        "token_hash",
        "access_token",
        "refresh_token",
        "raw_refresh_token",
        "csrf_token",
        "x-csrf-token",
        "x_csrf_token",
        "jwt_secret_key",
        "api_key",
        "secret",
        "client_secret",
        "database_url",
        "database_sync_url",
        "redis_url",
        "celery_broker_url",
        "celery_result_backend",
    }
)

MAX_REDACTION_DEPTH = 16


def is_sensitive_key(key: str) -> bool:
    """Return True if a mapping key names a credential, token, or secret."""
    normalized = key.strip().lower()
    return normalized in SENSITIVE_KEYS


def redact_value(value: Any, _depth: int = 0) -> Any:
    """Recursively scrub secret-bearing keys across dicts, lists, and tuples."""
    if _depth >= MAX_REDACTION_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        cleaned: dict[Any, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and is_sensitive_key(key):
                cleaned[key] = REDACTED_VALUE
            else:
                cleaned[key] = redact_value(item, _depth + 1)
        return cleaned
    if isinstance(value, list):
        return [redact_value(item, _depth + 1) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_value(item, _depth + 1) for item in value)
    return value


def redact_sensitive_fields(
    logger: Any,
    method_name: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    """Scrub secret-bearing keys recursively before structlog emission."""
    for key in list(event_dict.keys()):
        if isinstance(key, str) and is_sensitive_key(key):
            event_dict[key] = REDACTED_VALUE
        else:
            event_dict[key] = redact_value(event_dict[key], 1)
    return event_dict


def configure_logging(log_level: str = "INFO") -> None:
    """Configure stdlib logging and structlog JSON output."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=numeric_level,
        force=True,
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            redact_sensitive_fields,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger."""
    return structlog.get_logger(name)  # type: ignore[no-any-return]
