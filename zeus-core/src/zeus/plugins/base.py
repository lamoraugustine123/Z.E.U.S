"""Abstract base class for ZEUS plugins."""

from __future__ import annotations

import re
from typing import Any


def sanitize_tool_name(name: str) -> str:
    """OpenAI/OpenRouter reject dots etc. in function names (``^[a-zA-Z0-9_-]+$``);
    Ollama tolerates dotted names like ``fs.read``. Emit the sanitized form."""
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name)


class Tool:
    """Represents a callable tool exposed to the LLM (OpenAI function schema)."""

    def __init__(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        handler: Any,
        capability: str | None = None,
    ):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.handler = handler
        self.capability = capability

    def to_openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": sanitize_tool_name(self.name),
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ZeusPlugin:
    """Base class for all ZEUS plugins."""

    name: str = "base"
    version: str = "0.1.0"
    description: str = "Base plugin"
    capabilities: list[str] = []

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self._initialized = False

    def initialize(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        self._initialized = True

    def shutdown(self) -> None:
        self._initialized = False

    def get_tools(self) -> list[Tool]:
        """Return list of tools this plugin exposes to the LLM."""
        return []

    def is_initialized(self) -> bool:
        return self._initialized
