"""Cloud LLM provider fallback clients (OpenAI, Anthropic, Google)."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator

import httpx

logger = logging.getLogger("zeus.llm.cloud")


class CloudProvider(ABC):
    @abstractmethod
    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        stream: bool = False,
        **kwargs: Any,
    ) -> Any: ...

    @abstractmethod
    async def health_check(self) -> bool: ...


class OpenAIProvider(CloudProvider):
    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1", extra_headers: dict[str, str] | None = None):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.extra_headers = extra_headers or {}
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            headers = {"Authorization": f"Bearer {self.api_key}", **self.extra_headers}
            self._client = httpx.AsyncClient(
                timeout=60.0,
                headers=headers,
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        stream: bool = False,
        **kwargs: Any,
    ) -> Any:
        client = await self._get_client()
        payload = {"model": model, "messages": messages, "stream": stream, **kwargs}
        if stream:
            return self._stream_chat(client, payload)
        resp = await client.post(f"{self.base_url}/chat/completions", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def _stream_chat(
        self, client: httpx.AsyncClient, payload: dict[str, Any]
    ) -> AsyncIterator[str]:
        async with client.stream("POST", f"{self.base_url}/chat/completions", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                if line.startswith("data: "):
                    data = line[6:]
                    if data.strip() == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices", [])
                    if choices:
                        delta = choices[0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            yield content

    async def health_check(self) -> bool:
        try:
            client = await self._get_client()
            resp = await client.get(f"{self.base_url}/models")
            return resp.status_code == 200
        except Exception as exc:
            logger.warning("openai.health_check_failed: %s", str(exc))
            return False


class AnthropicProvider(CloudProvider):
    def __init__(self, api_key: str, base_url: str = "https://api.anthropic.com/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=60.0,
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        stream: bool = False,
        **kwargs: Any,
    ) -> Any:
        client = await self._get_client()
        # Anthropic requires system messages separate and no 'system' role in messages
        system = ""
        anthropic_messages = []
        for m in messages:
            if m.get("role") == "system":
                system = m.get("content", "")
            else:
                anthropic_messages.append(m)
        payload = {
            "model": model,
            "max_tokens": kwargs.pop("max_tokens", 1024),
            "messages": anthropic_messages,
            "stream": stream,
        }
        if system:
            payload["system"] = system
        payload.update(kwargs)
        resp = await client.post(f"{self.base_url}/messages", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def health_check(self) -> bool:
        try:
            client = await self._get_client()
            resp = await client.post(
                f"{self.base_url}/messages",
                json={
                    "model": "claude-3-haiku-20240307",
                    "max_tokens": 1,
                    "messages": [{"role": "user", "content": "hi"}],
                },
            )
            return resp.status_code in (200, 400)  # 400 means auth works but invalid msg
        except Exception as exc:
            logger.warning("anthropic.health_check_failed: %s", str(exc))
            return False


class GoogleProvider(CloudProvider):
    def __init__(self, api_key: str, base_url: str = "https://generativelanguage.googleapis.com/v1beta"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=60.0)
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        stream: bool = False,
        **kwargs: Any,
    ) -> Any:
        client = await self._get_client()
        contents = []
        for m in messages:
            role = "user" if m.get("role") in ("user", "system") else "model"
            contents.append({"role": role, "parts": [{"text": m.get("content", "")}]})
        payload = {"contents": contents, **kwargs}
        resp = await client.post(
            f"{self.base_url}/models/{model}:generateContent?key={self.api_key}",
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()

    async def health_check(self) -> bool:
        try:
            client = await self._get_client()
            resp = await client.get(f"{self.base_url}/models?key={self.api_key}")
            return resp.status_code == 200
        except Exception as exc:
            logger.warning("google.health_check_failed: %s", str(exc))
            return False


_PROVIDERS: dict[str, CloudProvider] = {}


def get_provider(provider: str, api_key: str) -> CloudProvider:
    key = f"{provider}:{api_key[:8]}"
    if key not in _PROVIDERS:
        if provider == "openai":
            _PROVIDERS[key] = OpenAIProvider(api_key)
        elif provider == "groq":
            _PROVIDERS[key] = OpenAIProvider(api_key, base_url="https://api.groq.com/openai/v1")
        elif provider == "openrouter":
            _PROVIDERS[key] = OpenAIProvider(
                api_key,
                base_url="https://openrouter.ai/api/v1",
                extra_headers={
                    "HTTP-Referer": "https://zeus.local",
                    "X-Title": "ZEUS Assistant",
                },
            )
        elif provider == "anthropic":
            _PROVIDERS[key] = AnthropicProvider(api_key)
        elif provider == "google":
            _PROVIDERS[key] = GoogleProvider(api_key)
        else:
            raise ValueError(f"Unknown cloud provider: {provider}")
    return _PROVIDERS[key]
