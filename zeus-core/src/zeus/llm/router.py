"""LLM router: local-first (Ollama) with cloud fallback.

Cloud is primary when enabled. ``ModelRouter`` picks the cloud model from
the detected task type and supplies a fallback chain; Ollama is the last
resort after the chain is exhausted.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, AsyncIterator

from zeus.config import get_settings, get_system_prompt
from zeus.database import get_database
from zeus.llm.cloud_fallback import CloudProvider, get_provider
from zeus.llm.model_router import ModelProfile, ModelRouter, TaskType, detect_task
from zeus.llm.ollama_client import OllamaClient
from zeus.plugins.registry import registry

logger = logging.getLogger("zeus.llm.router")


class LLMRouter:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._ollama: OllamaClient | None = None
        self._cloud_providers: dict[str, CloudProvider] = {}
        self.model_router = ModelRouter.from_cloud_settings(self.settings.cloud)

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
            "groq": self.settings.cloud.groq_api_key,
            "openrouter": self.settings.cloud.openrouter_api_key,
        }
        api_key = key_map.get(provider)
        if not api_key:
            return None
        if provider not in self._cloud_providers:
            self._cloud_providers[provider] = get_provider(provider, api_key)
        return self._cloud_providers[provider]

    def _resolve_selection(
        self, model: str | None = None, provider: str | None = None
    ) -> tuple[str | None, str | None]:
        if model is not None or provider is not None:
            if model is None or provider is None:
                p, m = get_active_selection()
                if model is None:
                    model = m
                if provider is None:
                    provider = p
            return provider, model
        return get_active_selection()

    def _explicit_cloud_model(self, model: str | None, provider: str | None = None) -> str | None:
        if model is None:
            return None
        if provider is not None:
            return model
        if provider == "ollama" or (provider is None and model == self.settings.ollama.model):
            return None
        if model == self.settings.ollama.model:
            return None
        return model

    def _cloud_candidates(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        explicit_model: str | None = None,
        provider: str | None = None,
    ) -> tuple[TaskType | None, list[tuple[str, CloudProvider, str]]]:
        """Ordered (provider_name, client, model) cloud attempts for a request."""
        if not self.settings.cloud.enabled:
            return None, []
        explicit = self._explicit_cloud_model(explicit_model, provider)
        if self.settings.cloud.model_routing_enabled:
            task, profiles = self.model_router.candidates(
                messages, tools=tools, explicit_model=explicit
            )
        else:
            task = detect_task(messages, tools=tools)
            profiles = [
                ModelProfile(
                    provider=self.settings.cloud.default_provider or "openrouter",
                    model=explicit or self.settings.cloud.default_model,
                )
            ]
        candidates: list[tuple[str, CloudProvider, str]] = []
        seen: set[tuple[str, str]] = set()
        for profile in profiles:
            client = self._cloud(profile.provider)
            if client is None or (profile.provider, profile.model) in seen:
                continue
            seen.add((profile.provider, profile.model))
            candidates.append((profile.provider, client, profile.model))
        if provider is not None:
            candidates = [c for c in candidates if c[0] == provider]
        if candidates:
            logger.info(
                "router.route task=%s models=%s explicit=%s routed=%s",
                task.value if task else None,
                [m for _, _, m in candidates],
                explicit,
                self.settings.cloud.model_routing_enabled and explicit is None,
            )
        return task, candidates

    async def health_check(self) -> dict[str, bool]:
        results: dict[str, bool] = {}
        try:
            results["ollama"] = await self.ollama.health_check()
        except Exception as exc:
            logger.warning("router.ollama_health_failed error=%s", str(exc))
            results["ollama"] = False
        for provider in ("openai", "anthropic", "google", "groq", "openrouter"):
            p = self._cloud(provider)
            results[provider] = bool(p and await p.health_check())
        return results

    async def list_models(self) -> list[dict[str, Any]]:
        try:
            return await self.ollama.list_models()
        except Exception as exc:
            logger.warning("router.list_models_failed: %s", str(exc))
            return []

    @staticmethod
    def _normalize_message(reply: Any) -> dict[str, Any]:
        """Return an Ollama-style message dict from any provider reply.

        OpenAI/OpenRouter/Groq replies carry ``choices[0].message``;
        Ollama replies already carry ``message``. Anthropic replies carry
        content blocks. Without this, cloud replies via chat()/chat_with_tools
        silently lose their content and tool calls.
        """
        if not isinstance(reply, dict):
            return {"content": str(reply or "")}
        if isinstance(reply.get("message"), dict):
            return reply["message"]
        choices = reply.get("choices") or []
        if choices:
            msg = choices[0].get("message") or choices[0].get("delta") or {}
            return dict(msg)
        content = reply.get("content")
        if isinstance(content, list):  # Anthropic content blocks
            text = "".join(
                b.get("text", "") for b in content
                if isinstance(b, dict) and b.get("type") == "text"
            )
            return {"content": text}
        candidates = reply.get("candidates") or []  # Google
        if candidates:
            parts = ((candidates[0].get("content") or {}).get("parts") or [])
            return {"content": "".join(p.get("text", "") for p in parts if isinstance(p, dict))}
        return {}

    @staticmethod
    def _adapt_messages_for_provider(client: Any, conversation: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert OpenAI-style image content parts to each provider's format.

        Messages without image parts pass through untouched.
        """
        if not any(isinstance(m.get("content"), list) for m in conversation if isinstance(m, dict)):
            return conversation
        kind = client.__class__.__name__
        adapted: list[dict[str, Any]] = []
        for m in conversation:
            content = m.get("content") if isinstance(m, dict) else None
            if not isinstance(content, list):
                adapted.append(m)
                continue
            text = "\n".join(
                p.get("text", "")
                for p in content
                if isinstance(p, dict) and p.get("type") == "text" and p.get("text")
            )
            urls = [
                p.get("image_url", {}).get("url", "")
                for p in content
                if isinstance(p, dict) and p.get("type") == "image_url"
            ]
            urls = [u for u in urls if u]
            if not urls:
                adapted.append({**m, "content": text})
                continue
            if isinstance(client, OllamaClient):
                b64s = [u.split(",", 1)[-1] for u in urls if "," in u]
                adapted.append({**m, "content": text, "images": b64s})
            elif kind == "AnthropicProvider":
                blocks: list[dict[str, Any]] = []
                if text:
                    blocks.append({"type": "text", "text": text})
                for u in urls:
                    header, _, data = u.partition(",")
                    media_type = header.split(";")[0].removeprefix("data:") or "image/png"
                    blocks.append({
                        "type": "image",
                        "source": {"type": "base64", "media_type": media_type, "data": data},
                    })
                adapted.append({**m, "content": blocks})
            elif kind == "GoogleProvider":
                adapted.append({**m, "content": text})
            else:  # OpenAI-compatible: keep parts, drop helper keys
                clean = {k: v for k, v in m.items() if k != "images"}
                adapted.append(clean)
        return adapted

    async def _chat_with_tools_provider(
        self,
        provider_client: Any,
        model: str,
        conversation: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Internal helper to chat with tools using a specific provider."""
        reply = await provider_client.chat(
            model, self._adapt_messages_for_provider(provider_client, conversation), stream=False, tools=tools
        )
        return reply

    async def chat_with_tools(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        max_tool_steps: int = 5,
        mood: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        provider: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Chat with tool calling support. Executes tool calls and feeds results back.
        Tries the routed cloud fallback chain (tool-calling task) first,
        then Ollama.
        """
        provider, model = self._resolve_selection(model, provider)
        mood = mood or self.settings.mood.mood
        system_prompt = get_system_prompt(mood)
        if tools is None:
            tools = registry.to_openai_schemas()

        _, cloud_candidates = self._cloud_candidates(messages, tools=tools, explicit_model=model, provider=provider)
        providers_to_try: list[tuple[str, Any]] = [
            (provider_name, (client, cloud_model))
            for provider_name, client, cloud_model in cloud_candidates
        ]
        providers_to_try.append(("ollama", (self.ollama, model or self.settings.ollama.model)))

        last_error = None
        for provider_name, (client, provider_model) in providers_to_try:
            try:
                # Reset conversation for each provider attempt
                current_conversation = [{"role": "system", "content": system_prompt}] + list(messages)
                step_results: list[dict[str, Any]] = []
                pending_permission: dict[str, Any] | None = None

                for step in range(max_tool_steps):
                    reply = await self._chat_with_tools_provider(
                        client, provider_model, current_conversation, tools
                    )

                    message = self._normalize_message(reply)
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
                            "model": provider_model,
                            "provider": provider_name,
                            "tool_calls_executed": step_results,
                        }

                    # Add assistant message with tool calls to conversation
                    current_conversation.append(message)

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
                            from zeus.utils.security import get_permission_manager, CAPABILITY_DESCRIPTIONS, HIGH_RISK

                            pm = get_permission_manager()
                            if not pm.check(tool_obj.capability):
                                if pm.needs_prompt(tool_obj.capability):
                                    result = {
                                        "error": f"Permission required: {tool_obj.capability}",
                                        "needs_prompt": True,
                                        "capability": tool_obj.capability,
                                        "description": CAPABILITY_DESCRIPTIONS.get(tool_obj.capability, ""),
                                        "high_risk": tool_obj.capability in HIGH_RISK,
                                        "previously_denied": pm.is_denied(tool_obj.capability),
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

                        step_results.append(
                            {
                                "tool_call_id": tc.get("id", ""),
                                "name": name,
                                "result": result,
                            }
                        )

                        # A pending permission must surface to the UI at once:
                        # stop here instead of feeding the refusal back to the
                        # LLM (which would just paraphrase it and bury the
                        # prompt). The caller grants/denies, then retries.
                        if isinstance(result, dict) and result.get("needs_prompt") and result.get("capability"):
                            previously_denied = result.get("previously_denied")
                            if previously_denied is None:
                                try:
                                    from zeus.utils.security import get_permission_manager

                                    previously_denied = get_permission_manager().is_denied(result["capability"])
                                except Exception:
                                    previously_denied = False
                            pending_permission = {
                                "needs_prompt": True,
                                "capability": result["capability"],
                                "description": result.get("description", ""),
                                "high_risk": bool(result.get("high_risk", False)),
                                "previously_denied": bool(previously_denied),
                                "pending_tool_call": {"name": name, "arguments": args},
                            }
                            break

                        # Feed tool result back as a message. OpenAI/OpenRouter
                        # require tool_call_id on tool messages (400 otherwise);
                        # Ollama ignores the extra field.
                        current_conversation.append(
                            {
                                "role": "tool",
                                "tool_call_id": str(tc.get("id") or f"call_{len(step_results)}"),
                                "content": str(result),
                            }
                        )

                    if pending_permission:
                        break

                if pending_permission:
                    return {
                        "message": {"content": ""},
                        "raw": {},
                        "model": provider_model,
                        "provider": provider_name,
                        "tool_calls_executed": step_results,
                        **pending_permission,
                    }

                # After max steps, get final response
                final = await self._chat_with_tools_provider(
                    client, provider_model, current_conversation, tools
                )
                return {
                    "message": self._normalize_message(final),
                    "raw": final,
                    "model": provider_model,
                    "provider": provider_name,
                    "tool_calls_executed": step_results,
                }
            except Exception as exc:
                logger.warning("router.chat_with_tools_failed provider=%s model=%s error=%s", provider_name, provider_model, str(exc))
                last_error = exc
                continue

        # All providers failed
        raise RuntimeError(
            f"All providers failed for chat_with_tools. Last error: {last_error}"
        ) from last_error

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        mood: str | None = None,
        stream: bool = False,
        provider: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Simple chat without tool calling. Tries the routed cloud fallback
        chain first, falls back to Ollama."""
        provider, model = self._resolve_selection(model, provider)
        mood = mood or self.settings.mood.mood
        system_prompt = get_system_prompt(mood)
        conversation = [{"role": "system", "content": system_prompt}] + list(messages)

        _, candidates = self._cloud_candidates(messages, explicit_model=model, provider=provider)
        for provider_name, client, cloud_model in candidates:
            try:
                reply = await client.chat(cloud_model, conversation, stream=stream, **kwargs)
                return {
                    "message": self._normalize_message(reply),
                    "raw": reply,
                    "model": cloud_model,
                    "provider": provider_name,
                    "tool_calls_executed": [],
                }
            except Exception as exc:
                logger.warning("router.simple_chat_cloud_failed error=%s model=%s provider=%s", str(exc), cloud_model, provider_name)

        # Fall back to Ollama
        ollama_model = model or self.settings.ollama.model
        try:
            reply = await self.ollama.chat(ollama_model, conversation, stream=stream, **kwargs)
            return {
                "message": self._normalize_message(reply),
                "raw": reply,
                "model": ollama_model,
                "provider": "ollama",
                "tool_calls_executed": [],
            }
        except Exception as exc:
            logger.warning("router.simple_chat_ollama_failed error=%s model=%s", str(exc), ollama_model)
            raise RuntimeError(
                "Both cloud and Ollama unavailable"
            ) from exc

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
        provider: str | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        provider, model = self._resolve_selection(model, provider)
        _, candidates = self._cloud_candidates(messages, explicit_model=model, provider=provider)

        yielded_any = False
        for provider_name, client, cloud_model in candidates:
            try:
                stream = await client.chat(cloud_model, messages, stream=True, **kwargs)
                async for chunk in stream:
                    yielded_any = True
                    yield chunk
                return
            except Exception as exc:
                logger.warning("router.stream_cloud_failed error=%s model=%s provider=%s", str(exc), cloud_model, provider_name)
                if yielded_any:
                    raise RuntimeError(
                        "Cloud stream failed mid-response; cannot fall back safely"
                    ) from exc
                continue

        # Fall back to Ollama
        ollama_model = model or self.settings.ollama.model
        try:
            stream = await self.ollama.chat(ollama_model, messages, stream=True, **kwargs)
            async for chunk in stream:
                yield chunk
            return
        except Exception as exc:
            logger.warning("router.stream_ollama_failed error=%s model=%s", str(exc), ollama_model)
            raise RuntimeError(
                "Both cloud and Ollama unavailable"
            ) from exc

    async def embeddings(self, text: str, model: str | None = None) -> list[float]:
        model = model or self.settings.ollama.embed_model
        try:
            return await self.ollama.embeddings(model, text)
        except Exception as exc:
            logger.warning("router.embeddings_failed error=%s", str(exc))
            return []


def get_active_selection() -> tuple[str | None, str | None]:
    db = get_database()
    provider = db.get_setting("active_provider")
    model = db.get_setting("active_model")
    return (provider or None, model or None)


def set_active_selection(provider: str | None, model: str | None) -> None:
    db = get_database()
    db.set_setting("active_provider", provider or "")
    db.set_setting("active_model", model or "")


_router: LLMRouter | None = None


def get_router() -> LLMRouter:
    global _router
    if _router is None:
        _router = LLMRouter()
    return _router
