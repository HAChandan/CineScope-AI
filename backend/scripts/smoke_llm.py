"""Smoke test: call the configured LLM once and print its reply.

Usage (from backend/):  uv run python scripts/smoke_llm.py
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `app` importable

from app.config import get_settings
from app.llm.factory import LLMConfigError, get_llm
from app.logging_config import setup_logging


def main() -> int:
    settings = get_settings()
    setup_logging(settings.log_level)
    print(f"Provider: {settings.llm_provider}  Model: {settings.llm_model}")

    try:
        llm = get_llm()
    except LLMConfigError as exc:
        print(f"Configuration error: {exc}")
        return 1

    start = time.perf_counter()
    reply = llm.invoke("Reply with the word OK")
    elapsed = time.perf_counter() - start
    print(f"Reply ({elapsed:.1f}s): {reply.text.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
