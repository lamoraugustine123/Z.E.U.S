"""REST API routes for the ZEUS backend."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Body, Response, UploadFile, File

from pydantic import BaseModel

from zeus.context.provider import get_context_provider
from zeus.config import get_settings, get_system_prompt, MOODS
from zeus.database import get_database
from zeus.llm.router import get_router
from zeus.llm.ollama_client import OllamaClient
from zeus.plugins.registry import registry
from zeus.utils.security import CAPABILITIES, CAPABILITY_DESCRIPTIONS, get_permission_manager

router = APIRouter(prefix="/api/v1")

logger = logging.getLogger("zeus.api.routes")


def _needs_web_search(message: str) -> bool:
    """Detect if a question likely needs web search for factual information."""
    lower = message.lower()
    # Questions about people, events, facts, current info
    triggers = [
        "who is", "who was", "what is", "what was", "when did", "where is", "where was",
        "how old", "when was", "why did", "what happened", "tell me about",
        "biography", "born", "died", "passed away", "death",
        "latest", "recent", "current", "news", "update",
        "population", "capital", "president", "prime minister",
        "song", "album", "movie", "book", "artist", "author",
    ]
    return any(t in lower for t in triggers)


async def _auto_web_search(query: str, max_results: int = 3) -> dict[str, Any]:
    """Perform web search and return results."""
    try:
        from zeus.plugins.web_search import WebSearchPlugin
        plugin = WebSearchPlugin()
        tools = plugin.get_tools()
        search_tool = tools[0]
        result = await search_tool.handler(query, max_results=max_results)
        return result
    except Exception as exc:
        logger.warning("Auto web search failed: %s", str(exc))
        return {"error": str(exc)}


def _format_search_answer(result: dict[str, Any]) -> str:
    """Format search results as a direct answer."""
    results = result.get("results", [])
    if not results:
        return ""
    
    lines = []
    for i, r in enumerate(results, 1):
        title = r.get('title', '')
        snippet = r.get('snippet', '')
        if title and snippet:
            lines.append(f"{title}: {snippet}")
    
    if lines:
        return "\n\n".join(lines)
    return ""


class ChatRequest:
    def __init__(
        self,
        message: str,
        conversation_id: int | None = None,
        model: str | None = None,
        stream: bool = True,
    ):
        self.message = message
        self.conversation_id = conversation_id
        self.model = model
        self.stream = stream


@router.post("/chat", tags=["chat"])
async def chat(
    message: str = "",
    conversation_id: int | None = None,
    model: str | None = None,
    provider: str = "local",
    already_saved: bool = False,
    payload: dict[str, Any] | None = Body(default=None),
) -> dict[str, Any]:
    attachments: list[dict[str, Any]] = []
    if payload:
        message = payload.get("message", message)
        conversation_id = payload.get("conversation_id", conversation_id)
        model = payload.get("model", model)
        provider = payload.get("provider", provider)
        already_saved = bool(payload.get("already_saved", already_saved))
        raw_attachments = payload.get("attachments") or []
        if isinstance(raw_attachments, list):
            attachments = [a for a in raw_attachments if isinstance(a, dict)]
    settings = get_settings()
    db = get_database()
    cid = conversation_id or db.create_conversation()
    # already_saved: frontend retrying the same user message after a
    # permission grant — the first attempt already stored it.
    if not already_saved:
        att_meta = [
            {
                "name": str(a.get("name", "file"))[:200],
                "type": str(a.get("type", ""))[:100],
                "size": int(a.get("size", 0) or 0),
                "kind": str(a.get("kind", "file")),
            }
            for a in attachments
        ]
        db.add_message(cid, "user", message, metadata={"attachments": att_meta} if att_meta else None)

    router_llm = get_router()
    
    # Load conversation history
    history_rows = db.get_messages(cid)
    history = [
        {"role": row["role"], "content": row["content"]}
        for row in history_rows
    ]
    
    # Auto web search for factual questions (add as context)
    search_context = ""
    used_search = False
    if _needs_web_search(message):
        search_result = await _auto_web_search(message)
        if "error" not in search_result:
            search_answer = _format_search_answer(search_result)
            if search_answer:
                search_context = f"\n\n[Web Search Context]:\n{search_answer}"
                used_search = True
    
    # Build messages with history + search context
    if search_context:
        # Append search context to the latest user message
        if history and history[-1]["role"] == "user":
            history[-1]["content"] += search_context
        else:
            history.append({"role": "user", "content": message + search_context})
    
    if provider == "groq":
        router_llm = get_router()
        p = router_llm._cloud("groq")
        if p is None:
            return {"error": "Groq not configured"}
        cloud_model = model or "openai/gpt-oss-20b"
        raw = await p.chat(cloud_model, history, stream=False)
        content = raw.get("choices", [{}])[0].get("message", {}).get("content", "")
        resolved_model = cloud_model
        db.add_message(cid, "assistant", content, metadata={"model": resolved_model, "provider": "groq", "tool_calls": []})
        return {
            "conversation_id": cid,
            "message": content,
            "model": resolved_model,
            "provider": "groq",
            "tool_calls": [],
            "token_usage": {},
        }

    # Use chat_with_tools for proper tool calling. Image attachments are
    # transformed into provider content parts on the latest user message;
    # the router adapts them per provider (Ollama images[], OpenAI parts,
    # Anthropic blocks). Non-image attachments are already in the text.
    image_urls = [
        str(a.get("data_url"))
        for a in attachments
        if a.get("kind") == "image" and str(a.get("data_url", "")).startswith("data:image/")
    ]
    if image_urls and history and history[-1]["role"] == "user":
        parts: list[dict[str, Any]] = [{"type": "text", "text": history[-1]["content"]}]
        parts += [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]
        history[-1] = {**history[-1], "content": parts}

    result = await router_llm.chat_with_tools(
        history, model=model, mood=settings.mood.mood, stream=False, max_tool_steps=12
    )

    content = _extract_content(result.get("message", {}))
    tool_calls = result.get("tool_calls_executed", [])
    # Actual model/provider that answered (routed cloud model or Ollama),
    # not merely the requested/default one.
    resolved_model = result.get("model") or model or settings.ollama.model
    resolved_provider = result.get("provider") or provider

    # Permission pending: surface it to the UI so it can prompt the user and
    # retry. Don't store a placeholder assistant message for an answer that
    # hasn't happened yet.
    if result.get("needs_prompt") and result.get("capability"):
        return {
            "conversation_id": cid,
            "message": "",
            "model": resolved_model,
            "provider": resolved_provider,
            "tool_calls": tool_calls,
            "token_usage": {},
            "needs_prompt": True,
            "capability": result["capability"],
            "description": result.get("description", ""),
            "high_risk": bool(result.get("high_risk", False)),
            "previously_denied": bool(result.get("previously_denied", False)),
            "pending_tool_call": result.get("pending_tool_call"),
        }

    db.add_message(
        cid,
        "assistant",
        content,
        metadata={"model": resolved_model, "provider": resolved_provider, "tool_calls": tool_calls},
    )
    
    # Token usage: Ollama fields, or OpenAI/OpenRouter `usage` for cloud replies
    raw = result.get("raw", {})
    usage = raw.get("usage", {}) if isinstance(raw, dict) else {}
    token_usage = {
        "prompt_tokens": raw.get("prompt_eval_count", 0) or usage.get("prompt_tokens", 0),
        "completion_tokens": raw.get("eval_count", 0) or usage.get("completion_tokens", 0),
        "total_tokens": (raw.get("prompt_eval_count", 0) + raw.get("eval_count", 0))
        or usage.get("total_tokens", 0),
    }
    
    return {
        "conversation_id": cid,
        "message": content,
        "model": resolved_model,
        "provider": resolved_provider,
        "tool_calls": tool_calls,
        "token_usage": token_usage,
    }


@router.get("/conversations", tags=["chat"])
async def list_conversations() -> list[dict[str, Any]]:
    db = get_database()
    rows = db.list_conversations()
    return [dict(r) for r in rows]


@router.post("/conversations", tags=["chat"])
async def create_conversation(title: str = "Untitled", model_used: str | None = None) -> dict[str, Any]:
    db = get_database()
    cid = db.create_conversation(title=title, model_used=model_used)
    return {"conversation_id": cid, "title": title}


@router.get("/conversations/{conversation_id}/messages", tags=["chat"])
async def get_messages(conversation_id: int) -> list[dict[str, Any]]:
    db = get_database()
    rows = db.get_messages(conversation_id)
    return [dict(r) for r in rows]


def _extract_content(reply: Any) -> str:
    if isinstance(reply, str):
        return reply
    if isinstance(reply, dict):
        # Ollama chat response wraps message in "message" key
        message = reply.get("message")
        if message is None:
            # reply is already the message dict
            message = reply
        if isinstance(message, dict):
            content = message.get("content", "")
            if content:
                return content
            # qwen3 models put response in thinking field
            return message.get("thinking", "")
        return str(reply)
    return str(reply)


# ---------- Permission routes ----------

@router.get("/permissions", tags=["permissions"])
async def list_permissions() -> list[dict[str, Any]]:
    pm = get_permission_manager()
    out = []
    for cap in sorted(CAPABILITIES):
        out.append(
            {
                "capability": cap,
                "description": CAPABILITY_DESCRIPTIONS.get(cap, ""),
                "granted": pm.check(cap),
                "needs_prompt": pm.needs_prompt(cap),
                "state": pm.state(cap).value,
                "high_risk": pm.is_high_risk(cap),
            }
        )
    return out


@router.post("/permissions/{capability}/grant", tags=["permissions"])
async def grant_permission(capability: str) -> dict[str, str]:
    pm = get_permission_manager()
    if capability not in CAPABILITIES:
        return {"error": f"Unknown capability: {capability}"}
    pm.grant(capability)
    return {"status": "granted", "capability": capability}


@router.post("/permissions/{capability}/deny", tags=["permissions"])
async def deny_permission(capability: str) -> dict[str, str]:
    pm = get_permission_manager()
    if capability not in CAPABILITIES:
        return {"error": f"Unknown capability: {capability}"}
    pm.deny(capability)
    return {"status": "denied", "capability": capability}


@router.get("/permissions/{capability}/check", tags=["permissions"])
async def check_permission(capability: str) -> dict[str, Any]:
    pm = get_permission_manager()
    if capability not in CAPABILITIES:
        return {"error": f"Unknown capability: {capability}"}
    return {
        "capability": capability,
        "granted": pm.check(capability),
        "needs_prompt": pm.needs_prompt(capability),
        "state": pm.state(capability).value,
        "previously_denied": pm.is_denied(capability),
        "high_risk": pm.is_high_risk(capability),
    }


class MoodRequest(BaseModel):
    mood: str


# ---------- Mood / system prompt ----------

@router.get("/mood", tags=["mood"])
async def get_mood() -> dict[str, Any]:
    settings = get_settings()
    return {
        "mood": settings.mood.mood,
        "moods": MOODS,
        "system_prompt": get_system_prompt(settings.mood.mood),
    }


@router.post("/mood", tags=["mood"])
async def set_mood(req: MoodRequest) -> dict[str, Any]:
    settings = get_settings()
    if req.mood not in MOODS:
        return {"error": f"Unknown mood: {req.mood}. Available: {MOODS}"}
    settings.mood.mood = req.mood
    return {
        "status": "ok",
        "mood": settings.mood.mood,
        "system_prompt": get_system_prompt(settings.mood.mood),
    }


# ---------- Automation execution ----------

class AutomationExecuteRequest(BaseModel):
    tool: str
    params: dict[str, Any] = {}


@router.post("/automation/execute", tags=["automation"])
async def execute_automation(req: AutomationExecuteRequest) -> dict[str, Any]:
    tool_obj = registry.get(req.tool)
    if not tool_obj:
        return {"error": f"Unknown tool: {req.tool}"}
    if tool_obj.capability:
        pm = get_permission_manager()
        if not pm.check(tool_obj.capability):
            if pm.needs_prompt(tool_obj.capability):
                return {
                    "error": f"Permission required: {tool_obj.capability}",
                    "needs_prompt": True,
                    "capability": tool_obj.capability,
                    "description": CAPABILITY_DESCRIPTIONS.get(tool_obj.capability, ""),
                    "high_risk": pm.is_high_risk(tool_obj.capability),
                    "previously_denied": pm.is_denied(tool_obj.capability),
                }
            return {"error": f"Permission denied: {tool_obj.capability}"}
    try:
        result = await tool_obj.handler(**req.params)
        return result
    except PermissionError as exc:
        return {"error": str(exc), "needs_prompt": True}
    except Exception as exc:
        return {"error": str(exc)}


# ---------- Context capture ----------

@router.get("/context/all", tags=["context"])
async def context_all() -> dict[str, Any]:
    return get_context_provider().capture_all()


@router.get("/context/screen", tags=["context"])
async def context_screen(monitor: int = 0) -> dict[str, Any]:
    return get_context_provider().get_screen()


@router.get("/context/window", tags=["context"])
async def context_window() -> dict[str, Any]:
    return get_context_provider().get_active_window() or {"status": "none"}


@router.get("/context/clipboard", tags=["context"])
async def context_clipboard() -> dict[str, Any]:
    return {"content": get_context_provider().get_clipboard()}


@router.post("/context/clipboard", tags=["context"])
async def context_clipboard_write(text: str) -> dict[str, str]:
    get_context_provider().set_clipboard(text)
    return {"status": "ok"}


@router.get("/context/clipboard/history", tags=["context"])
async def context_clipboard_history(limit: int = 20) -> dict[str, Any]:
    return {"history": get_context_provider().get_clipboard_history(limit=limit)}


# ---------- System Stats ----------

@router.get("/system/stats", tags=["system"])
async def system_stats() -> dict[str, Any]:
    """Get system health and performance stats."""
    import psutil
    import platform
    
    try:
        cpu_percent = psutil.cpu_percent(interval=0.1)
        cpu_freq = psutil.cpu_freq()
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        # GPU info (if available)
        gpu_info = {}
        try:
            import GPUtil
            gpus = GPUtil.getGPUs()
            if gpus:
                gpu = gpus[0]
                gpu_info = {
                    "name": gpu.name,
                    "load": gpu.load * 100,
                    "memory_used": gpu.memoryUsed,
                    "memory_total": gpu.memoryTotal,
                    "temperature": gpu.temperature,
                }
        except ImportError:
            pass
        
        return {
            "healthy": True,
            "platform": platform.system(),
            "platform_version": platform.version(),
            "cpu": {
                "usage_percent": cpu_percent,
                "frequency_mhz": cpu_freq.current if cpu_freq else 0,
                "cores_physical": psutil.cpu_count(logical=False),
                "cores_logical": psutil.cpu_count(logical=True),
            },
            "memory": {
                "used_gb": round(memory.used / (1024**3), 2),
                "total_gb": round(memory.total / (1024**3), 2),
                "usage_percent": memory.percent,
            },
            "disk": {
                "used_gb": round(disk.used / (1024**3), 2),
                "total_gb": round(disk.total / (1024**3), 2),
                "usage_percent": round((disk.used / disk.total) * 100, 1),
            },
            "gpu": gpu_info,
            "uptime_seconds": psutil.boot_time(),
        }
    except Exception as exc:
        logger.warning("Failed to get system stats: %s", str(exc))
        return {
            "healthy": False,
            "error": str(exc),
            "cpu": {"usage_percent": 0},
            "memory": {"usage_percent": 0, "used_gb": 0, "total_gb": 0},
            "disk": {"usage_percent": 0, "used_gb": 0, "total_gb": 0},
        }


# ---------- Models ----------

@router.get("/models", tags=["models"])
async def list_models(provider: str = "local") -> list[dict[str, Any]]:
    """List available models with metadata.

    provider=local (default): Ollama models. provider=openrouter: the routed
    cloud profiles (incl. OpenRouter) from ModelRouter, with cost/context/
    strengths/default flags. provider=groq: fixed Groq list.
    provider=all: local + cloud profiles + groq, de-duplicated — what the
    UI uses to resolve whichever model actually answered.
    """
    settings = get_settings()

    def _cloud_profiles() -> list[dict[str, Any]]:
        from zeus.llm.model_router import ModelRouter

        return ModelRouter.from_cloud_settings(settings.cloud).describe_profiles()

    def _groq_models() -> list[dict[str, Any]]:
        return [
            {"name": "openai/gpt-oss-20b", "model": "openai/gpt-oss-20b", "provider": "groq", "details": {"family": "gpt-oss", "parameter_size": "20B", "quantization_level": "fp16", "format": "gguf"}, "size": 0, "digest": "groq"},
            {"name": "openai/gpt-oss-120b", "model": "openai/gpt-oss-120b", "provider": "groq", "details": {"family": "gpt-oss", "parameter_size": "120B", "quantization_level": "fp16", "format": "gguf"}, "size": 0, "digest": "groq"},
        ]

    async def _local_models() -> list[dict[str, Any]]:
        client = OllamaClient(host=settings.ollama.host, timeout=settings.ollama.request_timeout)
        try:
            models = await client.list_models()
            for m in models:
                m.setdefault("provider", "ollama")
                m.setdefault("model", m.get("name"))
            return models
        except Exception as exc:
            logger.warning("Failed to list models: %s", str(exc))
            return []
        finally:
            await client.aclose()

    if provider == "openrouter":
        return _cloud_profiles()
    if provider == "groq":
        return _groq_models()
    if provider == "all":
        combined: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for m in await _local_models() + _cloud_profiles() + _groq_models():
            key = (str(m.get("provider")), str(m.get("name") or m.get("model")))
            if key not in seen:
                seen.add(key)
                combined.append(m)
        return combined
    return await _local_models()


@router.post("/tts/synthesize", tags=["voice"])
async def tts_synthesize(
    text: str,
    voice: str = "af_bella",
    speed: float = 1.0,
    lang: str = "en-us",
) -> Response:
    """Synthesize text to speech using Kokoro."""
    from zeus.tts.kokoro_tts import KokoroTTS

    settings = get_settings()
    tts = KokoroTTS(
        model_path=settings.voice.kokoro_model_path,
        voices_path=settings.voice.kokoro_voices_path,
    )
    if not tts.is_available():
        return Response(
            content=b'{"error":"kokoro-onnx not installed"}',
            media_type="application/json",
            status_code=503,
        )
    try:
        audio_bytes = tts.synthesize(text, voice=voice, speed=speed, lang=lang)
    except Exception as exc:
        logger.warning("TTS synthesis failed: %s", str(exc))
        return Response(
            content=f'{{"error":"{str(exc)}"}}'.encode(),
            media_type="application/json",
            status_code=503,
        )
    return Response(content=audio_bytes, media_type="audio/wav")


@router.post("/stt/transcribe", tags=["voice"])
async def stt_transcribe(file: UploadFile = File(...)) -> dict[str, Any]:
    """Transcribe uploaded audio using faster-whisper."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError:
        return {"error": "faster-whisper not installed"}
    try:
        import tempfile, os
        data = await file.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            tmp.write(data)
            path = tmp.name
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(path)
        text = " ".join(s.text for s in segments).strip()
        os.remove(path)
        return {"text": text}
    except Exception as exc:
        logger.warning("STT failed: %s", str(exc))
        return {"error": str(exc)}
