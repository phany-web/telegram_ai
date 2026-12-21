"""FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.api.webhook import router as webhook_router
from app.core.config import BotMode, get_settings
from app.core.logging import setup_logging
from app.database.redis import close_redis
from app.database.session import engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Starting %s (%s)", settings.app_name, settings.environment.value)

    bot = dp = None
    if settings.bot_mode == BotMode.WEBHOOK and settings.telegram_bot_token is not None:
        from app.bot.factory import create_bot, create_dispatcher, set_bot_commands

        bot = create_bot()
        dp = create_dispatcher()
        app.state.telegram_bot = bot
        app.state.telegram_dp = dp
        if settings.webhook_base_url:
            webhook_url = settings.webhook_base_url.rstrip("/") + settings.webhook_path
            secret = (
                settings.webhook_secret_token.get_secret_value() if settings.webhook_secret_token else None
            )
            await bot.set_webhook(
                url=webhook_url,
                secret_token=secret,
                allowed_updates=dp.resolve_used_update_types(),
            )
            await set_bot_commands(bot)
            logger.info("Telegram webhook registered at %s", webhook_url)

    try:
        yield
    finally:
        if dp is not None:
            await dp.storage.close()
        if bot is not None:
            await bot.session.close()
        await close_redis()
        await engine.dispose()
        logger.info("Shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        # Hide interactive API docs in production.
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        # Full details go to the server log; the client gets a generic message
        # so internal paths, SQL and secrets are never exposed.
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"success": False, "error": "Internal server error"})

    app.include_router(api_router, prefix=settings.api_prefix)
    app.include_router(webhook_router)

    # Serve the built React admin dashboard when present (e.g. single-container cloud deployment).
    dist_dir = settings.frontend_dist_dir.resolve()
    index_html = dist_dir / "index.html"
    if dist_dir.is_dir() and index_html.is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith(("api/", "telegram/")) or full_path in {"api", "telegram"}:
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_dir):
                return FileResponse(candidate)
            return FileResponse(index_html)

    return app


app = create_app()
