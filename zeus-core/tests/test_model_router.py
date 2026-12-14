"""Tests for task-based model routing (zeus.llm.model_router + router integration)."""

import asyncio
import logging

from zeus.config import CloudSettings
from zeus.llm.model_router import (
    ModelRouter,
    TaskType,
    detect_task,
)


def _msgs(text):
    return [{"role": "user", "content": text}]


# --- task detection -------------------------------------------------------

def test_detect_code_generation():
    assert detect_task(_msgs("write code for a function that sorts a list")) == TaskType.CODE_GENERATION
    assert detect_task(_msgs("debug this error in main.py:\n```\nTraceback...\n```")) == TaskType.CODE_GENERATION


def test_detect_code_review_precedes_code():
    assert detect_task(_msgs("please do a code review of this function, it is messy")) == TaskType.CODE_REVIEW


def test_detect_reasoning():
    assert detect_task(_msgs("analyze the trade-offs and compare these two approaches step by step")) == TaskType.REASONING


def test_detect_tool_calling_when_tools_present():
    tools = [{"type": "function", "function": {"name": "x"}}]
    assert detect_task(_msgs("write code to open chrome"), tools=tools) == TaskType.TOOL_CALLING


def test_detect_quick_response():
    assert detect_task(_msgs("hi")) == TaskType.QUICK_RESPONSE
    assert detect_task(_msgs("thanks!")) == TaskType.QUICK_RESPONSE


def test_detect_long_context():
    long_text = "some long document " * 3000  # >10k estimated tokens
    assert detect_task(_msgs(long_text)) == TaskType.LONG_CONTEXT


def test_detect_general_chat():
    assert detect_task(_msgs("Tell me a long story about the history of the Roman empire and its many legions")) == TaskType.GENERAL_CHAT


def test_system_prompt_ignored_for_detection():
    msgs = [{"role": "system", "content": "You are a coding assistant. function debug"},
            {"role": "user", "content": "hello there, how are you doing today my friend?"}]
    assert detect_task(msgs) != TaskType.CODE_GENERATION


# --- selection / fallback chain -------------------------------------------

def test_select_defaults_to_gpt4o_mini_not_claude():
    router = ModelRouter()
    task, profile = router.select(_msgs("write a function to parse JSON in python please"))
    assert task == TaskType.CODE_GENERATION
    assert profile.model == "openai/gpt-4o-mini"
    assert profile.provider == "openrouter"


def test_select_respects_explicit_model_verbatim():
    router = ModelRouter()
    _, profile = router.select(_msgs("hello"), explicit_model="some-vendor/custom-model")
    assert profile.model == "some-vendor/custom-model"


def test_select_resolves_alias():
    router = ModelRouter()
    _, profile = router.select(_msgs("hello"), explicit_model="fast")
    assert profile.model == "openai/gpt-5-mini"
    _, profile = router.select(_msgs("hello"), explicit_model="free")
    assert profile.model == "meta-llama/llama-3.1-70b-instruct"


def test_fallback_chain_primary_first_deduped_includes_default():
    router = ModelRouter()
    task = TaskType.TOOL_CALLING
    _, primary = router.select(_msgs("do a thing"), tools=[{"type": "function"}])
    chain = router.fallback_chain(task, primary)
    models = [p.model for p in chain]
    assert models[0] == primary.model == "openai/gpt-4o-mini"
    assert len(models) == len(set(models))
    assert "openai/gpt-4o-mini" in models  # configured default present
    assert len(models) >= 3  # real fallbacks beyond the primary


# --- config (Phase 1) -------------------------------------------------------

def test_cloud_settings_default_model_is_working_openrouter_model():
    c = CloudSettings()
    assert c.default_model == "nvidia/nemotron-3-super-120b-a12b"
    assert c.default_provider == "openrouter"
    assert c.model_routing_enabled is True
    assert "gpt-4o-mini" in c.model_profiles
    assert c.model_aliases["code"] == "gpt-4o-mini"


def test_cloud_default_model_env_override(monkeypatch):
    monkeypatch.setenv("ZEUS_CLOUD_DEFAULT_MODEL", "openai/gpt-3.5-turbo")
    assert CloudSettings().default_model == "openai/gpt-3.5-turbo"


def test_nested_settings_cloud_env_override(monkeypatch):
    from zeus.config import Settings

    monkeypatch.setenv("ZEUS_CLOUD_DEFAULT_MODEL", "openai/gpt-4o")
    assert Settings().cloud.default_model == "openai/gpt-4o"


# --- LLMRouter integration (fake providers, no network) -------------------

class FakeCloud:
    def __init__(self, fail_models=()):
        self.fail_models = set(fail_models)
        self.tried = []

    async def chat(self, model, messages, stream=False, **kwargs):
        self.tried.append(model)
        if model in self.fail_models:
            raise RuntimeError(f"model unavailable: {model}")
        return {"message": {"role": "assistant", "content": f"ok from {model}"}}

    async def health_check(self):
        return True


class FakeOllama:
    def __init__(self):
        self.tried = []

    async def chat(self, model, messages, stream=False, **kwargs):
        self.tried.append(model)
        return {"message": {"role": "assistant", "content": "ok from ollama"}}


def _make_router(fake_cloud, fake_ollama):
    from zeus.llm.router import LLMRouter

    r = LLMRouter()
    r._cloud = lambda provider: fake_cloud  # noqa: SLF001 - test stub
    r._ollama = fake_ollama  # noqa: SLF001
    return r


def test_router_chat_routes_and_falls_back_on_failure(caplog):
    fake = FakeCloud(fail_models={"openai/gpt-4o-mini"})
    ollama = FakeOllama()
    r = _make_router(fake, ollama)
    with caplog.at_level(logging.INFO, logger="zeus.llm.router"):
        result = asyncio.run(r.chat(_msgs("Tell me about the history of Rome in some detail please, including its emperors and legions")))
    assert fake.tried[0] == "openai/gpt-4o-mini"  # routed primary tried first
    assert len(fake.tried) >= 2  # fell back within cloud chain
    assert result["message"]["content"].startswith("ok from ")
    assert "router.route" in caplog.text and "general_chat" in caplog.text


def test_router_chat_all_cloud_fail_falls_back_to_ollama():
    router_model_router = ModelRouter()
    _, chain = router_model_router.candidates(_msgs("Tell me about the history of Rome in some detail please, including its emperors and legions"))
    all_models = {p.model for p in chain}
    fake = FakeCloud(fail_models=all_models)
    ollama = FakeOllama()
    r = _make_router(fake, ollama)
    result = asyncio.run(r.chat(_msgs("Tell me about the history of Rome in some detail please, including its emperors and legions")))
    assert result["message"]["content"] == "ok from ollama"
    assert ollama.tried  # ollama used as last resort


def test_router_chat_with_tools_uses_tool_calling_route():
    fake = FakeCloud()
    r = _make_router(fake, FakeOllama())
    tools = [{"type": "function", "function": {"name": "noop", "parameters": {"type": "object"}}}]
    result = asyncio.run(r.chat_with_tools(_msgs("open the browser please"), tools=tools))
    assert fake.tried[0] == "openai/gpt-4o-mini"  # TOOL_CALLING primary
    assert result["message"]["content"].startswith("ok from ")


class FakeStreamCloud:
    def __init__(self, fail_first=False):
        self.fail_first = fail_first
        self.tried = []

    async def chat(self, model, messages, stream=False, **kwargs):
        self.tried.append(model)
        if self.fail_first and len(self.tried) == 1:
            raise RuntimeError("primary stream unavailable")

        async def gen():
            yield "hello "
            yield "world"

        return gen()

    async def health_check(self):
        return True


def test_router_chat_stream_fallback_before_first_chunk():
    fake = FakeStreamCloud(fail_first=True)
    r = _make_router(fake, FakeOllama())
    chunks = asyncio.run(_collect(r.chat_stream(_msgs("Tell me about the history of Rome in some detail please, including its emperors and legions"))))
    assert "".join(chunks) == "hello world"
    assert len(fake.tried) >= 2


class FakeOpenAICloud:
    """OpenRouter/OpenAI wire format: choices[0].message, not Ollama message."""

    def __init__(self):
        self.tried = []

    async def chat(self, model, messages, stream=False, **kwargs):
        self.tried.append(model)
        return {"choices": [{"message": {"role": "assistant", "content": "cloud content here"}}]}

    async def health_check(self):
        return True


def test_router_normalizes_openai_format_reply():
    fake = FakeOpenAICloud()
    r = _make_router(fake, FakeOllama())
    result = asyncio.run(r.chat(_msgs("Tell me about the history of Rome in some detail please, including its emperors")))
    assert result["message"]["content"] == "cloud content here"


class FakeToolCloud:
    """First reply requests a (unknown) tool; second must carry tool_call_id."""

    def __init__(self):
        self.calls = []

    async def chat(self, model, messages, stream=False, **kwargs):
        self.calls.append(messages)
        if len(self.calls) == 1:
            return {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
                {"id": "call_123", "type": "function",
                 "function": {"name": "no_such_tool", "arguments": "{}"}}]}}]}
        tool_msgs = [m for m in messages if m.get("role") == "tool"]
        assert tool_msgs and tool_msgs[-1].get("tool_call_id") == "call_123", tool_msgs
        return {"choices": [{"message": {"role": "assistant", "content": "done after tool"}}]}

    async def health_check(self):
        return True


def test_router_chat_with_tools_sends_tool_call_id():
    fake = FakeToolCloud()
    r = _make_router(fake, FakeOllama())
    tools = [{"type": "function", "function": {"name": "noop", "parameters": {"type": "object"}}}]
    result = asyncio.run(r.chat_with_tools(_msgs("use a tool please"), tools=tools))
    assert result["message"]["content"] == "done after tool"
    assert result["tool_calls_executed"][0]["name"] == "no_such_tool"


def test_router_chat_reports_actual_model_and_provider():
    fake = FakeCloud(fail_models={"openai/gpt-4o-mini"})
    r = _make_router(fake, FakeOllama())
    result = asyncio.run(r.chat(_msgs("Tell me about the history of Rome in some detail please, including its emperors and legions")))
    assert result["model"] == fake.tried[-1]  # the fallback that actually answered
    assert result["model"] != "openai/gpt-4o-mini"
    assert result["provider"] == "openrouter"


def test_router_chat_ollama_fallback_reports_ollama():
    router_model_router = ModelRouter()
    _, chain = router_model_router.candidates(_msgs("Tell me about the history of Rome in some detail please, including its emperors and legions"))
    fake = FakeCloud(fail_models={p.model for p in chain})
    r = _make_router(fake, FakeOllama())
    result = asyncio.run(r.chat(_msgs("Tell me about the history of Rome in some detail please, including its emperors and legions")))
    assert result["provider"] == "ollama"
    assert result["model"]


def test_describe_profiles_marks_default():
    router = ModelRouter()
    profiles = router.describe_profiles()
    defaults = [p for p in profiles if p["is_default"]]
    assert [p["model"] for p in defaults] == ["openai/gpt-4o-mini"]
    assert all(p["provider"] == "openrouter" for p in profiles)
    assert all(p["strengths"] for p in profiles)


def test_list_models_openrouter_endpoint_shape():
    from zeus.api.routes import list_models as list_models_route

    models = asyncio.run(list_models_route(provider="openrouter"))
    assert models and all(m["provider"] == "openrouter" for m in models)
    assert any(m["is_default"] for m in models)


def test_tool_schema_names_sanitized_for_openai_and_resolvable():
    from zeus.plugins.base import Tool
    from zeus.plugins.registry import ToolRegistry

    async def _handler(**kwargs):
        return {}

    reg = ToolRegistry()
    reg.register(Tool("fs.read", "read a file", {"type": "object"}, _handler))
    schema = reg.to_openai_schemas()[0]
    assert schema["function"]["name"] == "fs_read"  # dots rejected by OpenAI/OpenRouter
    assert reg.get("fs.read") is not None
    assert reg.get("fs_read") is not None  # model replies with sanitized name


async def _collect(agen):
    return [c async for c in agen]


def test_router_surfaces_pending_permission_without_executing_tool(monkeypatch):
    """Ungranted capability (e.g. creating a file) must come back to the UI as
    needs_prompt immediately — handler not run, no follow-up LLM call."""
    from zeus.plugins.base import Tool
    from zeus.plugins.registry import registry
    from zeus.utils.security import PermissionManager

    executed = []

    async def handler(path, content):
        executed.append((path, content))
        return {"status": "ok", "path": path}

    registry.register(Tool("fs.write", "write a file", {"type": "object"}, handler, capability="filesystem.write"))
    pm = PermissionManager()  # undecided -> needs prompt
    monkeypatch.setattr("zeus.utils.security.get_permission_manager", lambda: pm)

    class FakeFileToolCloud:
        def __init__(self):
            self.calls = 0

        async def chat(self, model, messages, stream=False, **kwargs):
            self.calls += 1
            return {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
                {"id": "call_1", "type": "function",
                 "function": {"name": "fs_write", "arguments": '{"path": "/tmp/x.txt", "content": "hi"}'}}]}}]}

        async def health_check(self):
            return True

    fake = FakeFileToolCloud()
    try:
        r = _make_router(fake, FakeOllama())
        result = asyncio.run(r.chat_with_tools(_msgs("create a file please"), tools=[]))
    finally:
        registry.unregister("fs.write")
    assert result.get("needs_prompt") is True
    assert result["capability"] == "filesystem.write"
    assert result["pending_tool_call"]["name"] in ("fs_write", "fs.write")
    assert fake.calls == 1  # short-circuited: no second LLM round-trip
    assert executed == []


def test_permission_manager_restores_and_notifies_on_change():
    """Decisions round-trip through the persist callback (DB settings table
    in production) so grants survive restarts."""
    import json

    from zeus.utils.security import PermissionManager, PermissionState

    saved = {}
    pm = PermissionManager(on_change=lambda cap, state: saved.update({cap: state.value}))
    pm.grant("filesystem.write")
    pm.deny("shell.execute")
    assert saved == {"filesystem.write": "granted", "shell.execute": "denied"}

    restored = PermissionManager(initial={k: PermissionState(v) for k, v in json.loads(json.dumps(saved)).items()})
    assert restored.check("filesystem.write") is True
    assert restored.needs_prompt("filesystem.write") is False
    assert restored.check("shell.execute") is False
    # Denied is not permanent: a fresh ask re-prompts instead of silently failing.
    assert restored.is_denied("shell.execute") is True
    assert restored.needs_prompt("shell.execute") is True


def test_router_reprompts_after_denial(monkeypatch):
    """After the user denies once, asking again must surface needs_prompt
    again (flagged previously_denied) — not a silent permission failure."""
    from zeus.plugins.base import Tool
    from zeus.plugins.registry import registry
    from zeus.utils.security import PermissionManager

    executed = []

    async def handler(path, content):
        executed.append((path, content))
        return {"status": "ok", "path": path}

    registry.register(Tool("fs.write", "write a file", {"type": "object"}, handler, capability="filesystem.write"))
    pm = PermissionManager(initial={})
    pm.deny("filesystem.write")
    monkeypatch.setattr("zeus.utils.security.get_permission_manager", lambda: pm)

    class FakeFileToolCloud:
        async def chat(self, model, messages, stream=False, **kwargs):
            return {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
                {"id": "call_1", "type": "function",
                 "function": {"name": "fs_write", "arguments": '{"path": "/tmp/x.txt", "content": "hi"}'}}]}}]}

        async def health_check(self):
            return True

    try:
        r = _make_router(FakeFileToolCloud(), FakeOllama())
        result = asyncio.run(r.chat_with_tools(_msgs("create the file again please"), tools=[]))
    finally:
        registry.unregister("fs.write")
    assert result.get("needs_prompt") is True
    assert result["capability"] == "filesystem.write"
    assert result["previously_denied"] is True
    assert executed == []

