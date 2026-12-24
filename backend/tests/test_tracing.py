"""LangSmith tracing switch (Phase B11)."""

import os

import pytest
from pydantic import SecretStr

from app.config import get_settings
from app.tracing import configure_tracing


def test_configure_tracing(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings().model_copy()
    for name in ("LANGSMITH_TRACING", "LANGSMITH_API_KEY", "LANGSMITH_PROJECT"):
        monkeypatch.delenv(name, raising=False)

    settings.langsmith_tracing, settings.langsmith_api_key = True, None
    assert configure_tracing(settings) is False  # no key: stays off
    assert os.environ["LANGSMITH_TRACING"] == "false"

    settings.langsmith_api_key = SecretStr("test-key")
    settings.langsmith_project = "cinescope-test"
    assert configure_tracing(settings) is True
    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_API_KEY"] == "test-key"
    assert os.environ["LANGSMITH_PROJECT"] == "cinescope-test"

    settings.langsmith_tracing = False
    assert configure_tracing(settings) is False
    assert os.environ["LANGSMITH_TRACING"] == "false"
