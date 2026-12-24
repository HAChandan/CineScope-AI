"""Logging setup shared by the API and the scripts."""

import logging

LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"

# Third-party loggers that are very chatty at INFO.
_NOISY_LOGGERS = (
    "httpx",
    "httpx2",
    "httpcore",
    "urllib3",
    "google_genai",
    "anthropic",
    "openai",
    "primp",  # HTTP client used by ddgs (DuckDuckGo fallback)
    "ddgs",
)


def setup_logging(level: str | int = "INFO") -> None:
    """Configure the root logger with the project format.

    Safe to call more than once: `force=True` replaces handlers from an earlier call.
    """
    if isinstance(level, str):
        level = logging.getLevelNamesMapping().get(level.strip().upper(), logging.INFO)
    logging.basicConfig(level=level, format=LOG_FORMAT, force=True)
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(max(level, logging.WARNING))
