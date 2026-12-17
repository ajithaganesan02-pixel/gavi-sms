"""FastAPI application entrypoint for GaviSMS Platform (port 8003)."""

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.api.v1.api import api_router
from app.api.v1.endpoints import compat_gateway
from app.core.config import get_settings
from app.core.exceptions import AppException, RateLimitExceededException
from app.core.logging_config import setup_logging
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.services.queue_worker import worker_manager

settings = get_settings()
setup_logging(debug=settings.app_debug)
logger = logging.getLogger("gavisms.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize PostgreSQL schema/seeds and manage background outbox worker."""
    logger.info("Booting %s on port %s...", settings.app_name, settings.app_port)
    db = SessionLocal()
    try:
        init_db(db)
    except Exception as exc:
        logger.warning("Database auto-init warning: %s", exc)
    finally:
        db.close()

    worker_manager.start()
    try:
        yield
    finally:
        await worker_manager.stop()
        logger.info("%s shut down cleanly.", settings.app_name)


def create_application() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "GaviSMS Platform — Android SMS Gateway Local Server bridge with Sandbox "
            "Simulator fallback, PostgreSQL Outbox Queue, Sliding-Window Rate Limiter, "
            "API Key management, Bulk SMS campaigns, and Real-Time Logs."
        ),
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
        headers = {}
        if isinstance(exc, RateLimitExceededException):
            headers["Retry-After"] = str(exc.retry_after_seconds)
        return JSONResponse(
            status_code=exc.status_code,
            headers=headers,
            content={
                "success": False,
                "code": exc.code,
                "detail": exc.detail,
                "status_code": exc.status_code,
            },
        )

    @app.get("/", include_in_schema=False)
    def root_redirect():
        return RedirectResponse(url="/api/docs")

    @app.get("/health", tags=["Monitoring"])
    def health_check():
        return {
            "status": "healthy",
            "app": settings.app_name,
            "version": settings.app_version,
            "port": settings.app_port,
        }

    app.include_router(api_router, prefix="/api/v1")
    app.include_router(compat_gateway.router)
    return app


app = create_application()
