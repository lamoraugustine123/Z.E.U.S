"""LLM router: local-first (Ollama) with cloud fallback."""

from __future__ import annotations

import logging
from typing import Any, AsyncIterator

from zeus.config import get_settings
from zeus.llm.cloud_fallback import CloudProvider, get_provider
from zeus.llm.ollama_client import OllamaClient

logger = logging.getLogger("zeus.llm.router")


class LLMRouter:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._ollama: OllamaClient | None = None
        self._cloud_providers: dict[str, CloudProvider] = {}

    @property
    def ollama(self) -> OllamaClient:
        if self._ollama is None:
            self._ollama = OllamaClient(
                host=self.settings.ollama.host,
                timeout=self.settings.ollama.request_timeout,
            )
        return self._ollama

    def _cloud(self, provider: str) -> CloudProvider | None:
        if not self.settings.cloud.enabled:
            return None
        key_map = {
            "openai": self.settings.cloud.openai_api_key,
            "anthropic": self.settings.cloud.anthropic_api_key,
            "google": self.settings.cloud.google_api_key,
        }
        api_key = key_map.get(provider)
        if not api_key:
            return None
        if provider not in self._cloud_providers:
            self._cloud_providers[provider] = get_provider(provider, api_key)
        return self._cloud_providers[provider]

    async def health_check(self) -> dict[str, bool]:
        results: dict[str, bool] = {}
        try:
            results["ollama"] = await self.ollama.health_check()
        except Exception as exc:
            logger.warning("router.ollama_health_failed error=%s", str(exc))
            results["ollama"] = False
        for provider in ("openai", "anthropic", "google"):
            p = self._cloud(provider)
            results[provider] = bool(p and await p.health_check())
        return results

    async def list_models(self) -> list[dict[str, Any]]:
        try:
            return await self.ollama.list_models()
        except Exception as exc:
            logger.warning("router.list_models_failed: %s", str(exc))
            return []

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        stream: bool = False,
        prefer_local: bool = True,
        **kwargs: Any,
    ) -> Any:
        model = model or self.settings.ollama.model

        # Try Ollama first (local-first)
        if prefer_local:
            try:
                return await self.ollama.chat(model, messages, stream=stream, **kwargs)
            except Exception as exc:
                logger.warning("router.ollama_chat_failed error=%s model=%s", str(exc), model)

        # Fall back to cloud
        cloud_provider = self.settings.cloud.default_provider or "openai"
        p = self._cloud(cloud_provider)
        if p is None:
            raise RuntimeError(
                "Ollama unavailable and no cloud provider configured with API key"
            )
        cloud_model = model if model != self.settings.ollama.model else self.settings.cloud.default_model
        return await p.chat(cloud_model, messages, stream=stream, **kwargs)

    async def chat_stream(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        model = model or self.settings.ollama.model
        try:
            async for chunk in self.ollama.chat(model, messages, stream=True, **kwargs):
                yield chunk
            return
        except Exception as exc:
            logger.warning("router.stream_ollama_failed error=%s model=%s", str(exc), model)

        cloud_provider = self.settings.cloud.default_provider or "openai"
        p = self._cloud(cloud_provider)
        if p is None:
            raise RuntimeError(
                "Ollama unavailable and no cloud provider configured with API key"
            )
        async for chunk in p.chat(
            self.settings.cloud.default_model, messages, stream=True, **kwargs
        ):
            yield chunk

    async def embeddings(self, text: str, model: str | None = None) -> list[float]:
        model = model or self.settings.ollama.embed_model
        try:
            return await self.ollama.embeddings(model, text)
        except Exception as exc:
            logger.warning("router.embeddings_failed error=%s", str(exc))
            return []


_router: LLMRouter | None = None


def get_router() -> LLMRouter:
    global _router
    if _router is None:
        _router = LLMRouter()
    return _router
