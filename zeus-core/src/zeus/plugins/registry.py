"""Tool registry for LLM function calling."""

from __future__ import annotations

from typing import Any

from zeus.plugins.base import Tool, sanitize_tool_name


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def register_many(self, tools: list[Tool]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> Tool | None:
        tool = self._tools.get(name)
        if tool is not None:
            return tool
        # Models calling cloud providers see sanitized names (fs_read);
        # resolve them back to the registered dotted name (fs.read).
        sanitized = sanitize_tool_name(name)
        for key, candidate in self._tools.items():
            if sanitize_tool_name(key) == sanitized:
                return candidate
        return None

    def list(self) -> list[str]:
        return list(self._tools.keys())

    def to_openai_schemas(self) -> list[dict[str, Any]]:
        return [tool.to_openai_schema() for tool in self._tools.values()]

    def unregister(self, name: str) -> bool:
        return self._tools.pop(name, None) is not None


registry = ToolRegistry()
