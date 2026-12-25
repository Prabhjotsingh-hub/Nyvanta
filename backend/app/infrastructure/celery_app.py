"""Celery application configuration for NYVANTA background workers."""

from typing import Any

from celery import Celery
from celery.signals import setup_logging

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

logger = get_logger(__name__)


def create_celery_app() -> Celery:
    """Create and configure Celery app with JSON serialization and safe defaults."""
    settings = get_settings()
    app = Celery(
        "nyvanta",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.infrastructure.tasks.smoke"],
    )
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=settings.celery_task_soft_time_limit,
        task_time_limit=settings.celery_task_time_limit,
        task_default_retry_delay=settings.celery_task_default_retry_delay,
        task_default_queue="default",
        result_expires=3600,
        broker_connection_retry_on_startup=True,
    )
    app.autodiscover_tasks(["app.infrastructure.tasks"])
    return app


@setup_logging.connect  # type: ignore[untyped-decorator]
def _configure_worker_logging(**kwargs: Any) -> None:
    """Ensure Celery worker emits structured JSON logs matching the API."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("celery_logging_configured", app_env=settings.app_env)


celery_app = create_celery_app()
