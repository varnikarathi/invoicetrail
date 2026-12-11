"""LLM and embedding provider factory."""

from __future__ import annotations

from app.config import Settings, get_settings
from app.providers.base import LLMProvider
from app.providers.gemini import GeminiLLMProvider
from app.providers.mock import MockLLMProvider
from app.providers.ollama import OllamaLLMProvider


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    cfg = settings or get_settings()
    provider_name = cfg.llm_provider.strip().lower()
    if provider_name == "mock":
        return MockLLMProvider()
    if provider_name == "ollama":
        return OllamaLLMProvider(
            base_url=cfg.ollama_base_url,
            llm_model=cfg.ollama_llm_model,
            embedding_model=cfg.ollama_embedding_model,
        )
    if provider_name == "gemini":
        if not cfg.gemini_api_key:
            raise ValueError("GEMINI_API_KEY must be set when LLM_PROVIDER=gemini")
        return GeminiLLMProvider(
            api_key=cfg.gemini_api_key,
            llm_model=cfg.gemini_llm_model,
            embedding_model=cfg.gemini_embedding_model,
        )
    raise ValueError(f"Unsupported LLM_PROVIDER: {cfg.llm_provider!r}")
