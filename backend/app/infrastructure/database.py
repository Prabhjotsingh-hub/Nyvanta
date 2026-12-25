"""Async SQLAlchemy 2.0 database engine, session factory, and health probe."""

import asyncio
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings, get_settings


class Base(DeclarativeBase):
    """Declarative base for future domain ORM models (introduced in Phase 2+)."""


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_db(settings: Settings | None = None) -> None:
    """Initialize global async engine and session factory with pooling."""
    global _engine, _session_factory
    cfg = settings or get_settings()
    _engine = create_async_engine(
        cfg.database_url,
        echo=cfg.debug,
        pool_pre_ping=True,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        pool_timeout=cfg.db_pool_timeout_seconds,
    )
    _session_factory = async_sessionmaker(
        bind=_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


def get_engine() -> AsyncEngine:
    """Return initialized async engine, initializing lazily if needed."""
    if _engine is None:
        init_db()
    assert _engine is not None
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return initialized async session factory, initializing lazily if needed."""
    if _session_factory is None:
        init_db()
    assert _session_factory is not None
    return _session_factory


async def dispose_db() -> None:
    """Dispose active connection pool on application shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a scoped AsyncSession for FastAPI dependency injection."""
    factory = get_session_factory()
    async with factory() as session:
        yield session


async def check_postgres_health(timeout_seconds: float = 2.0) -> tuple[bool, str | None]:
    """Verify PostgreSQL connectivity and pgvector extension presence."""
    try:
        async with asyncio.timeout(timeout_seconds):
            engine = get_engine()
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                result = await conn.execute(
                    text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                )
                has_vector = result.scalar_one_or_none() == "vector"
                if not has_vector:
                    return False, "pgvector_extension_missing"
                return True, None
    except TimeoutError:
        return False, "timeout"
    except Exception:
        return False, "connection_failed"
