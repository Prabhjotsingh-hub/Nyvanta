"""Reusable database session dependency for FastAPI routes."""

from app.infrastructure.database import get_db_session

__all__ = ["get_db_session"]
