"""NYVANTA FastAPI application entrypoint."""

import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, auth, health, system, users
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.infrastructure.database import dispose_db, init_db
from app.infrastructure.redis import close_redis, init_redis

logger = get_logger(__name__)
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage infrastructure lifecycle cleanly during startup and shutdown."""
    settings: Settings = app.state.settings
    configure_logging(settings.log_level)
    logger.info(
        "application_starting",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )
    init_db(settings)
    init_redis(settings)
    try:
        yield
    finally:
        await close_redis()
        await dispose_db()
        logger.info("application_stopped", app_name=settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory enabling clean isolated testing."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    app = FastAPI(
        title=f"{cfg.app_name} API",
        version=cfg.app_version,
        description=(
            "AI-Powered Legal Intelligence & Case Analysis Platform "
            "(Educational & Research Use Only)."
        ),
        docs_url="/docs" if cfg.app_env != "production" else None,
        redoc_url="/redoc" if cfg.app_env != "production" else None,
        openapi_url="/openapi.json" if cfg.app_env != "production" else None,
        lifespan=lifespan,
    )
    app.state.settings = cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "X-CSRF-Token",
            "Idempotency-Key",
        ],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_rid = request.headers.get("X-Request-ID", "").strip()
        if incoming_rid and _REQUEST_ID_PATTERN.match(incoming_rid):
            request_id = incoming_rid
        else:
            request_id = f"req_{uuid.uuid4().hex}"
        request.state.request_id = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if (
            request.url.path.startswith(f"{cfg.api_v1_prefix}/auth")
            or request.url.path.startswith(f"{cfg.api_v1_prefix}/admin")
            or request.url.path == f"{cfg.api_v1_prefix}/users/me"
        ):
            response.headers["Cache-Control"] = "no-store"
        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response

    register_exception_handlers(app)

    # Unversioned health probes
    app.include_router(health.router)

    # Versioned API routes
    app.include_router(system.router, prefix=cfg.api_v1_prefix)
    app.include_router(auth.router, prefix=cfg.api_v1_prefix)
    app.include_router(users.router, prefix=cfg.api_v1_prefix)
    app.include_router(admin.router, prefix=cfg.api_v1_prefix)

    return app


app = create_app()
