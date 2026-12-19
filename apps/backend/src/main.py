import asyncio
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager, nullcontext, suppress
from datetime import UTC, datetime
from pathlib import Path

import httpx
from anthropic import AsyncAnthropic
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from src.common.database import open_database
from src.common.logger import configure_logging, get_logger
from src.common.settings import Settings, get_settings
from src.routes.exception_handlers import register_exception_handlers
from src.routes.request_logging import register_request_logging
from src.routes.router import api_router
from src.services.ingestion_service import run_fetch_loop
from src.services.sample_service import load_sample_articles
from src.services.topic_service import reclassify_articles

logger = get_logger(__name__)


@asynccontextmanager
async def run_lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    db = await open_database(settings.database_path)
    app.state.db = db
    try:
        if settings.sample_mode:
            # Some sample headlines have no drone word, so the rules would hide them.
            await load_sample_articles(datetime.now(UTC), db)
        else:
            await reclassify_articles(db)
        async with httpx.AsyncClient() as http, open_anthropic_client(settings) as anthropic_client:
            app.state.http = http
            app.state.anthropic_client = anthropic_client
            fetch_task = (
                None
                if settings.sample_mode
                else asyncio.create_task(run_fetch_loop(settings, http, anthropic_client, db))
            )
            logger.info(
                "app.started",
                is_sample_mode=settings.sample_mode,
                is_claude_enabled=anthropic_client is not None,
            )
            try:
                yield
            finally:
                if fetch_task is not None:
                    fetch_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await fetch_task
    finally:
        await db.close()
        logger.info("app.stopped")


def open_anthropic_client(settings: Settings) -> AbstractAsyncContextManager[AsyncAnthropic | None]:
    # Sample articles and authors are invented, so paying to judge them would be a waste.
    if settings.anthropic_api_key is None or settings.sample_mode:
        return nullcontext()
    # Automatic retries would multiply the wait and the cost; the page has a "Try again" button.
    return AsyncAnthropic(api_key=settings.anthropic_api_key.get_secret_value(), max_retries=0)


def load_settings_or_exit() -> Settings:
    try:
        return get_settings()
    except ValidationError as error:
        # A missing key is the most likely first-run problem, so show it without a traceback.
        problems = [
            ": ".join(
                [
                    *(str(field).upper() for field in problem["loc"]),
                    problem["msg"].removeprefix("Value error, "),
                ]
            )
            for problem in error.errors()
        ]
        lines = ["Invalid configuration:", *(f"- {problem}" for problem in problems)]
        raise SystemExit("\n".join(lines)) from None


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or load_settings_or_exit()
    configure_logging(app_settings.log_level)

    app = FastAPI(title="Drone news", lifespan=run_lifespan)
    app.state.settings = app_settings
    register_exception_handlers(app)
    register_request_logging(app)
    app.include_router(api_router)
    _serve_web_page(app, app_settings.web_dist_path)
    return app


def _serve_web_page(app: FastAPI, web_dist_path: Path) -> None:
    """Add this after the API routes, because it answers every path they do not."""
    if not (web_dist_path / "index.html").is_file():
        logger.warning("web.build_missing", web_dist_path=str(web_dist_path))
        return
    app.mount("/", StaticFiles(directory=web_dist_path, html=True), name="web")
