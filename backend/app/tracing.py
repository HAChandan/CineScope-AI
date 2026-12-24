"""LangSmith tracing switch.

LangChain/LangGraph send traces when the *process environment* has `LANGSMITH_TRACING=true`
and `LANGSMITH_API_KEY`. Our settings come from `backend/.env` through pydantic-settings,
which doesn't export them, so `configure_tracing()` copies them into `os.environ`. Call it
once at startup (the API lifespan and the scripts do).
"""

import logging
import os

from app.config import Settings

logger = logging.getLogger(__name__)


def configure_tracing(settings: Settings) -> bool:
    """Turn LangSmith tracing on or off from the settings. Returns True when it's on."""
    key = settings.langsmith_api_key.get_secret_value() if settings.langsmith_api_key else ""
    if settings.langsmith_tracing and not key:
        logger.warning("LANGSMITH_TRACING=true but LANGSMITH_API_KEY is empty: tracing stays off")
    enabled = bool(settings.langsmith_tracing and key)

    os.environ["LANGSMITH_TRACING"] = "true" if enabled else "false"
    if enabled:
        os.environ["LANGSMITH_API_KEY"] = key
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
        logger.info("LangSmith tracing on (project %r)", settings.langsmith_project)
    return enabled
