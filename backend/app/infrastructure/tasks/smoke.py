"""Harmless Phase 1 infrastructure smoke-test Celery task."""

from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.infrastructure.celery_app import celery_app

logger = get_logger(__name__)
settings = get_settings()


@celery_app.task(  # type: ignore[untyped-decorator]
    name="nyvanta.smoke.ping",
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_kwargs={"max_retries": settings.celery_task_max_retries},
)
def smoke_ping(self: Any, payload: str = "ping") -> dict[str, str]:
    """Echo a harmless payload to verify Celery worker execution and serialization."""
    task_id = getattr(self.request, "id", None) or "eager"
    logger.info("smoke_ping_executed", task_id=task_id, payload=payload)
    return {
        "status": "ok",
        "task_id": str(task_id),
        "echo": payload,
        "executed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
