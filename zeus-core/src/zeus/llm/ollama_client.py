"""Async Ollama API client."""

from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger("zeus.llm.ollama")


class OllamaClient:
    def __init__(self, host: str = "http://localhost:11434", timeout: float = 60.0):
        self.host = host.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=1, max=5),
        reraise=True,
    )
    async def health_check(self) -> bool:
        try:
            client = await self._get_client()
            resp = await client.get(f"{self.host}/api/tags")
            return resp.status_code == 200
        except Exception as exc:
            logger.warning("ollama.health_check_failed: %s", str(exc))
            return False

    async def list_models(self) -> list[dict[str, Any]]:
        client = await self._get_client()
        resp = await client.get(f"{self.host}/api/tags")
        resp.raise_for_status()
        data = resp.json()
        return data.get("models", [])

    async def pull_model(self, model: str) -> AsyncIterator[dict[str, Any]]:
        client = await self._get_client()
        async with client.stream(
            "POST",
            f"{self.host}/api/pull",
            json={"name": model, "stream": True},
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.strip():
                    yield json.loads(line)

    async def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        stream: bool = False,
        tools: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> Any:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": stream,
            **kwargs,
        }
        if tools:
            payload["tools"] = tools
        client = await self._get_client()
        if stream:
            return await self._stream_chat(client, payload)
        resp = await client.post(f"{self.host}/api/chat", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def _stream_chat(
        self, client: httpx.AsyncClient, payload: dict[str, Any]
    ) -> AsyncIterator[str]:
        async with client.stream("POST", f"{self.host}/api/chat", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                message = chunk.get("message", {})
                content = message.get("content", "")
                if content:
                    yield content
                if chunk.get("done"):
                    break

    async def embeddings(self, model: str, prompt: str) -> list[float]:
        client = await self._get_client()
        resp = await client.post(
            f"{self.host}/api/embeddings", json={"model": model, "prompt": prompt}
        )
        resp.raise_for_status()
        return resp.json().get("embedding", [])
