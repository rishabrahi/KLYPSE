"""Spliceform Studio FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.database.connection import close_db, init_db
from app.services.ffmpeg_service import ffmpeg_bin, ffprobe_bin
from app.websocket.manager import ws_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging("DEBUG" if settings.APP_ENV == "development" else "INFO")
    await init_db()
    await ws_manager.start_redis_listener()
    yield
    await ws_manager.stop_redis_listener()
    await close_db()


def create_app() -> FastAPI:
    settings = get_settings()
    docs_enabled = settings.APP_ENV != "production"

    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "error": {
                    "code": f"http_{exc.status_code}",
                    "message": exc.detail,
                },
            },
            headers=exc.headers,
        )

    @app.get("/health", tags=["System"])
    async def healthcheck():
        return {
            "status": "ok",
            "mode": settings.APP_MODE,
            "storage_provider": settings.STORAGE_PROVIDER,
            "ffmpeg_available": ffmpeg_bin() is not None,
            "ffprobe_available": ffprobe_bin() is not None,
        }

    app.include_router(api_router)
    return app


app = create_app()
