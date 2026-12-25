"""Unit tests for Celery smoke-test task configuration and execution."""

from app.infrastructure.celery_app import celery_app
from app.infrastructure.tasks.smoke import smoke_ping


def test_celery_uses_json_serialization() -> None:
    assert celery_app.conf.task_serializer == "json"
    assert celery_app.conf.result_serializer == "json"
    assert "json" in celery_app.conf.accept_content


def test_smoke_ping_task_runs_synchronously() -> None:
    result = smoke_ping.run("nyvanta-check")
    assert result["status"] == "ok"
    assert result["echo"] == "nyvanta-check"
    assert result["executed_at"].endswith("Z")
