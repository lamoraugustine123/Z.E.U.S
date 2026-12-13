"""Task-based model selection for cloud providers.

Detects the kind of task a request represents (code, reasoning, tool
calling, quick replies, long context, ...) and picks the best configured
model profile for it, with a deterministic fallback chain if the preferred
model is unavailable or fails.

All profiles default to the OpenRouter provider (OpenAI-compatible), so a
single API key serves every profile. ``provider`` stays per-profile so a
profile can be pointed at a direct provider later.
"""

from __future__ import annotations

import logging
import re
from enum import Enum

from pydantic import BaseModel, Field

logger = logging.getLogger("zeus.llm.model_router")

# ~10k tokens by the usual ~4 chars/token estimate (plan: LONG_CONTEXT).
LONG_CONTEXT_CHARS = 40_000


class TaskType(str, Enum):
    GENERAL_CHAT = "general_chat"
    CODE_GENERATION = "code_generation"
    CODE_REVIEW = "code_review"
    REASONING = "reasoning"
    TOOL_CALLING = "tool_calling"
    QUICK_RESPONSE = "quick_response"
    LONG_CONTEXT = "long_context"


class ModelProfile(BaseModel):
    provider: str = "openrouter"
    model: str
    strengths: list[TaskType] = Field(default_factory=list)
    cost_tier: str = "low"  # free | low | medium | high
    context_window: int = 128_000


def default_profiles() -> dict[str, ModelProfile]:
    """Fresh copies of the built-in profiles, keyed by profile name."""
    return {
        "gpt-4o-mini": ModelProfile(
            provider="openrouter",
            model="openai/gpt-4o-mini",
            strengths=[
                TaskType.GENERAL_CHAT,
                TaskType.CODE_GENERATION,
                TaskType.TOOL_CALLING,
                TaskType.REASONING,
                TaskType.QUICK_RESPONSE,
            ],
            cost_tier="low",
            context_window=128_000,
        ),
        "claude-sonnet": ModelProfile(
            provider="openrouter",
            model="anthropic/claude-sonnet-4.6",
            strengths=[
                TaskType.CODE_GENERATION,
                TaskType.CODE_REVIEW,
                TaskType.REASONING,
                TaskType.LONG_CONTEXT,
            ],
            cost_tier="high",
            context_window=200_000,
        ),
        "gpt-4o": ModelProfile(
            provider="openrouter",
            model="openai/gpt-4o",
            strengths=[TaskType.REASONING, TaskType.CODE_REVIEW, TaskType.LONG_CONTEXT],
            cost_tier="high",
            context_window=128_000,
        ),
        "llama-3.1-70b": ModelProfile(
            provider="openrouter",
            model="meta-llama/llama-3.1-70b-instruct",
            strengths=[TaskType.CODE_GENERATION, TaskType.REASONING, TaskType.LONG_CONTEXT],
            cost_tier="free",
            context_window=128_000,
        ),
        "gpt-5-mini": ModelProfile(
            provider="openrouter",
            model="openai/gpt-5-mini",
            strengths=[TaskType.QUICK_RESPONSE, TaskType.GENERAL_CHAT],
            cost_tier="low",
            context_window=128_000,
        ),
        "nemotron-3-super": ModelProfile(
            provider="openrouter",
            model="nvidia/nemotron-3-super-120b-a12b",
            strengths=[TaskType.CODE_GENERATION, TaskType.REASONING, TaskType.TOOL_CALLING, TaskType.LONG_CONTEXT],
            cost_tier="free",
            context_window=1_000_000,
        ),
        "nemotron-3-ultra": ModelProfile(
            provider="openrouter",
            model="nvidia/nemotron-3-ultra-550b-a55b",
            strengths=[TaskType.REASONING, TaskType.CODE_REVIEW, TaskType.LONG_CONTEXT],
            cost_tier="free",
            context_window=1_000_000,
        ),
        "nemotron-3.5-lightning": ModelProfile(
            provider="openrouter",
            model="nvidia/nemotron-3-5-lightning-30b-a3b",
            strengths=[TaskType.QUICK_RESPONSE, TaskType.GENERAL_CHAT],
            cost_tier="free",
            context_window=128_000,
        ),
        "moonshot-k2.5": ModelProfile(
            provider="openrouter",
            model="moonshotai/kimi-k2.5",
            strengths=[TaskType.QUICK_RESPONSE, TaskType.GENERAL_CHAT],
            cost_tier="low",
            context_window=128_000,
        ),
        "deepseek-v4.1-flash": ModelProfile(
            provider="openrouter",
            model="deepseek/deepseel-v4.1-flash",
            strengths=[TaskType.CODE_GENERATION, TaskType.QUICK_RESPONSE],
            cost_tier="low",
            context_window=128_000,
        ),
        "glm-5.3-flash": ModelProfile(
            provider="openrouter",
            model="z-ai/glm-5.3-flash",
            strengths=[TaskType.QUICK_RESPONSE, TaskType.GENERAL_CHAT],
            cost_tier="low",
            context_window=128_000,
        ),
        "gpt-oss-20b": ModelProfile(
            provider="openrouter",
            model="openai/gpt-oss-20b",
            strengths=[TaskType.CODE_GENERATION, TaskType.QUICK_RESPONSE],
            cost_tier="low",
            context_window=128_000,
        ),
        "laguna-xs-2.1": ModelProfile(
            provider="openrouter",
            model="poolside/laguna-xs-2.1",
            strengths=[TaskType.QUICK_RESPONSE, TaskType.GENERAL_CHAT],
            cost_tier="low",
            context_window=128_000,
        ),
        "llama-3.2-90b-vision-intruct": ModelProfile(
            provider="openrouter",
            model="meta/llama-3.2-90b-vision-intruct",
            strengths=[TaskType.QUICK_RESPONSE, TaskType.GENERAL_CHAT],
            cost_tier="low",
            context_window=128_000,
        ),
        "mstral-large-4-1t-1-52b": ModelProfile(
            provider="openrouter",
            model="mistralai/mstral-large-4-1t-1-52b",
            strengths=[TaskType.REASONING, TaskType.CODE_GENERATION],
            cost_tier="medium",
            context_window=128_000,
        ),
    }


MODEL_ALIASES: dict[str, str] = {
    "default": "gpt-4o-mini",
    "general": "gpt-4o-mini",
    "chat": "gpt-4o-mini",
    "code": "gpt-4o-mini",
    "tools": "gpt-4o-mini",
    "tool": "gpt-4o-mini",
    "fast": "gpt-5-mini",
    "quick": "gpt-5-mini",
    "cheap": "gpt-5-mini",
    "free": "llama-3.1-70b",
    "reasoning": "gpt-4o",
    "smart": "gpt-4o",
    "claude": "claude-sonnet",
    "sonnet": "claude-sonnet",
    "long": "claude-sonnet",
    "nemotron": "nemotron-3-super",
    "ultra": "nemotron-3-ultra",
    "moonshot": "moonshot-k2.5",
    "deepseek": "deepseek-v4.1-flash",
    "glm": "glm-5.3-flash",
    "gpt-oss": "gpt-oss-20b",
    "laguna": "laguna-xs-2.1",
    "llama-vision": "llama-3.2-90b-vision-intruct",
    "mstral": "mstral-large-4-1t-1-52b",
}

# Preferred profile per task. Expensive models (Claude Sonnet, GPT-4o) are
# fallbacks only, never the primary for a task.
TASK_DEFAULTS: dict[TaskType, str] = {
    TaskType.GENERAL_CHAT: "gpt-4o-mini",
    TaskType.CODE_GENERATION: "gpt-4o-mini",
    TaskType.CODE_REVIEW: "gpt-4o-mini",
    TaskType.REASONING: "gpt-4o-mini",
    TaskType.TOOL_CALLING: "gpt-4o-mini",
    TaskType.QUICK_RESPONSE: "gpt-4o-mini",
    TaskType.LONG_CONTEXT: "gpt-4o-mini",
}

_CODE_KEYWORDS = (
    "write code", "write a function", "debug", "refactor", "implement",
    "fix the bug", "fix this error", "stack trace", "unit test", "script",
    "algorithm", "class ", "def ", "function", "regex", "compile",
)
_REVIEW_KEYWORDS = (
    "code review", "review this", "review my", "critique", "refactor review",
    "check my code", "review the code", "review this code", "review this pull",
)
_REASONING_KEYWORDS = (
    "analyze", "analyse", "compare", "explain why", "pros and cons",
    "step by step", "reason about", "trade-offs", "tradeoffs", "evaluate",
    "which is better", "why does", "plan how",
)
_CODE_HINTS = (".py", ".js", ".ts", ".tsx", ".rs", ".go", ".java", ".rb", ".php", ".sh", "```")
_GREETING_RE = re.compile(r"^(hi|hey|hello|yo|thanks|thank you|ok|okay|sure|yes|no)\b[!.\s]*$", re.IGNORECASE)


def _message_text(messages: list[dict] | str) -> str:
    if isinstance(messages, str):
        return messages
    parts: list[str] = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        if m.get("role") == "system":
            continue
        content = m.get("content", "")
        if isinstance(content, str):
            parts.append(content)
    return "\n".join(parts)


def estimate_tokens(text: str) -> int:
    return len(text) // 4


def detect_task(
    messages: list[dict] | str,
    tools: list | None = None,
) -> TaskType:
    """Classify a request. Precedence: tools > long context > review >
    code > reasoning > quick > general."""
    if tools:
        return TaskType.TOOL_CALLING

    text = _message_text(messages)
    if estimate_tokens(text) > 10_000 or len(text) > LONG_CONTEXT_CHARS:
        return TaskType.LONG_CONTEXT

    lowered = text.lower()
    if any(k in lowered for k in _REVIEW_KEYWORDS):
        return TaskType.CODE_REVIEW
    if any(k in lowered for k in _CODE_KEYWORDS) or any(h in lowered for h in _CODE_HINTS) \
            or ("```" in text):
        return TaskType.CODE_GENERATION
    if any(k in lowered for k in _REASONING_KEYWORDS):
        return TaskType.REASONING

    stripped = text.strip()
    if stripped and (len(stripped) < 60 or _GREETING_RE.match(stripped)):
        return TaskType.QUICK_RESPONSE
    return TaskType.GENERAL_CHAT


_COST_ORDER = {"free": 0, "low": 1, "medium": 2, "high": 3}


class ModelRouter:
    """Selects a model profile for a task, with a fallback chain."""

    def __init__(
        self,
        profiles: dict[str, ModelProfile] | None = None,
        aliases: dict[str, str] | None = None,
        default_profile: str = "gpt-4o-mini",
        default_provider: str = "openrouter",
        default_model: str = "openai/gpt-4o-mini",
        task_defaults: dict[TaskType, str] | None = None,
    ) -> None:
        self.profiles = profiles if profiles else default_profiles()
        self.aliases = {**MODEL_ALIASES, **(aliases or {})}
        self.default_profile = default_profile
        self.default_provider = default_provider
        self.default_model = default_model
        self.task_defaults = {**TASK_DEFAULTS, **(task_defaults or {})}

    @classmethod
    def from_cloud_settings(cls, cloud: object) -> ModelRouter:
        return cls(
            profiles=getattr(cloud, "model_profiles", None) or None,
            aliases=getattr(cloud, "model_aliases", None) or None,
            default_provider=getattr(cloud, "default_provider", "openrouter") or "openrouter",
            default_model=getattr(cloud, "default_model", "openai/gpt-4o-mini")
            or "openai/gpt-4o-mini",
        )

    def resolve_profile(self, name_or_alias: str) -> ModelProfile | None:
        """Resolve a profile name, alias, or bare model id to a profile."""
        if not name_or_alias:
            return None
        key = name_or_alias.strip().lower()
        if key in self.profiles:
            return self.profiles[key]
        target = self.aliases.get(key)
        if target and target in self.profiles:
            return self.profiles[target]
        for profile in self.profiles.values():
            if profile.model.lower() == name_or_alias.strip().lower():
                return profile
        return None

    def task_profile(self, task: TaskType) -> ModelProfile:
        name = self.task_defaults.get(task) or self.default_profile
        profile = self.resolve_profile(name)
        if profile is not None:
            return profile
        return ModelProfile(provider=self.default_provider, model=self.default_model)

    def select(
        self,
        messages: list[dict] | str,
        tools: list | None = None,
        explicit_model: str | None = None,
    ) -> tuple[TaskType, ModelProfile]:
        """Pick (task, profile). An explicit non-alias model is respected."""
        task = detect_task(messages, tools=tools)
        if explicit_model:
            resolved = self.resolve_profile(explicit_model)
            if resolved is not None:
                return task, resolved
            return task, ModelProfile(provider=self.default_provider, model=explicit_model)
        return task, self.task_profile(task)

    def fallback_chain(self, task: TaskType, primary: ModelProfile) -> list[ModelProfile]:
        """Primary first, then other profiles strong at this task (cheapest
        first), then the default profile. De-duplicated by model id."""
        chain: list[ModelProfile] = []
        seen: set[str] = set()

        def add(p: ModelProfile) -> None:
            if p.model not in seen:
                seen.add(p.model)
                chain.append(p)

        add(primary)
        same_task = [p for p in self.profiles.values() if task in p.strengths]
        same_task.sort(key=lambda p: (_COST_ORDER.get(p.cost_tier, 1), p.model))
        for p in same_task:
            add(p)
        default = self.resolve_profile(self.default_profile)
        if default is not None:
            add(default)
        for p in sorted(self.profiles.values(), key=lambda p: (_COST_ORDER.get(p.cost_tier, 1), p.model)):
            add(p)
        # Always offer the configured default model as a last cloud resort.
        configured = self.resolve_profile(self.default_model)
        if configured is not None:
            add(configured)
        elif self.default_model not in seen:
            add(ModelProfile(provider=self.default_provider, model=self.default_model))
        return chain

    def candidates(
        self,
        messages: list[dict] | str,
        tools: list | None = None,
        explicit_model: str | None = None,
    ) -> tuple[TaskType, list[ModelProfile]]:
        task, primary = self.select(messages, tools=tools, explicit_model=explicit_model)
        return task, self.fallback_chain(task, primary)

    def describe_profiles(self) -> list[dict]:
        """UI/API-friendly listing of every configured profile."""
        out: list[dict] = []
        for name, profile in self.profiles.items():
            aliases = [a for a, target in self.aliases.items() if target == name]
            vendor = profile.model.split("/")[0] if "/" in profile.model else ""
            out.append({
                "name": profile.model,
                "model": profile.model,
                "provider": profile.provider,
                "profile": name,
                "cost_tier": profile.cost_tier,
                "context_window": profile.context_window,
                "strengths": [s.value for s in profile.strengths],
                "aliases": aliases,
                "is_default": profile.model == self.default_model,
                "size": 0,
                "digest": profile.provider,
                "details": {
                    "family": vendor or profile.provider,
                    "parameter_size": f"{profile.context_window // 1000}k ctx",
                    "quantization_level": profile.cost_tier,
                    "format": profile.provider,
                },
            })
        return out
