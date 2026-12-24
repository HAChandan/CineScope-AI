"""One `get_llm()` for every provider.

The provider and model come from settings (`LLM_PROVIDER`, `LLM_MODEL`), so switching
providers is a `.env` change only. Agents call `get_llm()` and never import a provider class.
"""

import logging
import warnings
from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from pydantic import SecretStr

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Some Gemini models use fixed sampling and warn on every call that `temperature` is ignored.
# That's expected and harmless, so don't flood the logs with it.
warnings.filterwarnings("ignore", message=r".*uses fixed sampling defaults.*", category=UserWarning)


class LLMConfigError(RuntimeError):
    """The selected LLM provider is missing required configuration (usually an API key)."""


def _require(value: SecretStr | str | None, env_var: str, provider: str) -> str:
    """Return the value as a plain string, or raise a readable error if it isn't set."""
    if value is None:
        raise LLMConfigError(
            f"LLM_PROVIDER is '{provider}' but {env_var} is not set. "
            f"Add {env_var}=... to backend/.env (see .env.example), "
            "or change LLM_PROVIDER to a provider you have a key for."
        )
    return value.get_secret_value() if isinstance(value, SecretStr) else value


def _provider_kwargs(settings: Settings) -> dict[str, Any]:
    """Provider-specific arguments for `init_chat_model` (keys, endpoints)."""
    provider = settings.llm_provider
    match provider:
        case "google_genai":
            return {"api_key": _require(settings.google_api_key, "GOOGLE_API_KEY", provider)}
        case "anthropic":
            return {"api_key": _require(settings.anthropic_api_key, "ANTHROPIC_API_KEY", provider)}
        case "openai":
            return {"api_key": _require(settings.openai_api_key, "OPENAI_API_KEY", provider)}
        case "azure_openai":
            return {
                "api_key": _require(
                    settings.azure_openai_api_key, "AZURE_OPENAI_API_KEY", provider
                ),
                "azure_endpoint": _require(
                    settings.azure_openai_endpoint, "AZURE_OPENAI_ENDPOINT", provider
                ),
                "api_version": _require(
                    settings.azure_openai_api_version,
                    "AZURE_OPENAI_API_VERSION",
                    provider,
                ),
                "azure_deployment": _require(
                    settings.azure_openai_deployment,
                    "AZURE_OPENAI_DEPLOYMENT",
                    provider,
                ),
            }
    raise LLMConfigError(f"Unsupported LLM_PROVIDER: {provider!r}")


def get_llm(
    temperature: float | None = None,
    streaming: bool = False,
    settings: Settings | None = None,
) -> BaseChatModel:
    """Create the chat model configured in settings.

    Args:
        temperature: overrides `LLM_TEMPERATURE` when given.
        streaming: ask the provider to stream tokens (used by the Writer agent).
        settings: mainly for tests; defaults to `get_settings()`.

    Raises:
        LLMConfigError: if the selected provider's key or required settings are missing.
    """
    settings = settings or get_settings()
    kwargs = _provider_kwargs(settings)
    kwargs.update(
        temperature=settings.llm_temperature if temperature is None else temperature,
        max_retries=settings.llm_max_retries,
        timeout=settings.llm_timeout_s,
    )
    if streaming:
        kwargs["streaming"] = True

    logger.debug(
        "Creating LLM provider=%s model=%s streaming=%s",
        settings.llm_provider,
        settings.llm_model,
        streaming,
    )
    return init_chat_model(
        model=settings.llm_model,
        model_provider=settings.llm_provider,
        **kwargs,
    )
