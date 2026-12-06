"""LLM router: local-first (Ollama) with cloud fallback."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, AsyncIterator

from zeus.config import get_settings, get_system_prompt
from zeus.llm.cloud_fallback import CloudProvider, get_provider
from zeus.llm.ollama_client import OllamaClient
from zeus.plugins.registry import registry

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

    async def chat_with_tools(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        max_tool_steps: int = 5,
        mood: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Chat with tool calling support. Executes tool calls and feeds results back."""
        model = model or self.settings.ollama.model
        mood = mood or self.settings.mood.mood
        system_prompt = get_system_prompt(mood)
        if tools is None:
            tools = registry.to_openai_schemas()

        # Build the conversation with tool results, prepending system prompt
        conversation = [{"role": "system", "content": system_prompt}] + list(messages)
        all_results: list[dict[str, Any]] = []

        for step in range(max_tool_steps):
            reply = await self.ollama.chat(
                model, conversation, stream=False, tools=tools
            )

            message = reply.get("message", {})
            tool_calls = message.get("tool_calls", [])

            if not tool_calls:
                # Fallback: parse tool calls from text content/thinking
                text = message.get("content", "") or message.get("thinking", "")
                if text:
                    tool_calls = self._parse_tool_calls_from_text(text)

            if not tool_calls:
                # No tool calls - return the final response
                return {
                    "message": message,
                    "raw": reply,
                    "tool_calls_executed": all_results,
                }

            # Add assistant message with tool calls to conversation
            conversation.append(message)

            # Execute each tool call
            for tc in tool_calls:
                func = tc.get("function", {})
                name = func.get("name", "")
                args = func.get("arguments", {})

                if isinstance(args, str):
                    import json

                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}

                tool_obj = registry.get(name)
                if not tool_obj:
                    result = {"error": f"Unknown tool: {name}"}
                elif tool_obj.capability:
                    from zeus.utils.security import get_permission_manager

                    pm = get_permission_manager()
                    if not pm.check(tool_obj.capability):
                        if pm.needs_prompt(tool_obj.capability):
                            result = {
                                "error": f"Permission required: {tool_obj.capability}",
                                "needs_prompt": True,
                                "capability": tool_obj.capability,
                            }
                        else:
                            result = {
                                "error": f"Permission denied: {tool_obj.capability}"
                            }
                    else:
                        try:
                            result = await tool_obj.handler(**args)
                        except Exception as exc:
                            result = {"error": str(exc)}
                else:
                    try:
                        result = await tool_obj.handler(**args)
                    except Exception as exc:
                        result = {"error": str(exc)}

                all_results.append(
                    {
                        "tool_call_id": tc.get("id", ""),
                        "name": name,
                        "result": result,
                    }
                )

                # Feed tool result back as a message
                conversation.append(
                    {
                        "role": "tool",
                        "content": str(result),
                    }
                )

        # After max steps, get final response
        final = await self.ollama.chat(
            model, conversation, stream=False, tools=tools
        )
        return {
            "message": final.get("message", {}),
            "raw": final,
            "tool_calls_executed": all_results,
        }

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        mood: str | None = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Simple chat without tool calling."""
        model = model or self.settings.ollama.model
        mood = mood or self.settings.mood.mood
        system_prompt = get_system_prompt(mood)
        conversation = [{"role": "system", "content": system_prompt}] + list(messages)
        reply = await self.ollama.chat(model, conversation, stream=stream, **kwargs)
        return {
            "message": reply.get("message", {}),
            "raw": reply,
            "tool_calls_executed": [],
        }

    def _parse_tool_calls_from_text(self, text: str) -> list[dict[str, Any]]:
        """Parse tool calls from model text output when structured calls are absent."""
        tool_calls: list[dict[str, Any]] = []
        pattern = r'\{\s*"name"\s*:\s*"([^"]+)"\s*,\s*"arguments"\s*:\s*(\{.*?\})\s*\}'
        for match in re.finditer(pattern, text, re.DOTALL):
            name = match.group(1)
            try:
                args = json.loads(match.group(2))
            except json.JSONDecodeError:
                args = {}
            tool_calls.append(
                {
                    "id": f"call_{len(tool_calls)}",
                    "function": {"name": name, "arguments": args},
                }
            )
        return tool_calls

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
