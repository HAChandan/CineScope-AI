"""FastAPI app: lifespan (pools, checkpointer, graph, caches), CORS and the `/api` routers.

Run it with `uv run python run.py` (Windows-safe event loop; see run.py).
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import routes_chat, routes_health, routes_schema, routes_threads
from app.config import get_settings
from app.db.connection import close_pools, create_pools
from app.db.sql_tools import get_data_date_range, get_schema_summary
from app.graph.builder import build_graph
from app.logging_config import setup_logging
from app.memory.checkpointer import create_checkpointer
from app.tracing import configure_tracing

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(settings.log_level)
    configure_tracing(settings)
    pools = await create_pools(settings)
    try:
        checkpointer = await create_checkpointer(pools.app)
        await get_schema_summary()  # warm the caches the SQL agent and prompts use
        await get_data_date_range()
        app.state.pools = pools
        app.state.checkpointer = checkpointer
        app.state.graph = build_graph(checkpointer)
        app.state.active_threads = set()  # threads with a run in progress (see routes_chat)
        logger.info(
            "CineScope AI API ready (LLM: %s / %s)", settings.llm_provider, settings.llm_model
        )
        yield
    finally:
        await close_pools()
        logger.info("CineScope AI API stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="CineScope AI",
        version="0.1.0",
        description="Multi-agent business analyst over the dvdrental database and the web.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (routes_health, routes_threads, routes_chat, routes_schema):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
