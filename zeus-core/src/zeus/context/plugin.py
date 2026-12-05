"""Context plugin: exposes context awareness tools (screen, window, clipboard) to the LLM."""

from __future__ import annotations

from typing import Any

from zeus.context.provider import get_context_provider
from zeus.plugins.base import Tool, ZeusPlugin


class ContextPlugin(ZeusPlugin):
    name = "context"
    version = "0.1.0"
    description = "Context awareness: screen capture, active window, clipboard history"
    capabilities: list[str] = []

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="context.screen",
                description="Capture the current screen and return dimensions/monitor info.",
                parameters={
                    "type": "object",
                    "properties": {
                        "monitor": {
                            "type": "integer",
                            "description": "Monitor index (0 = all, 1+ = specific)",
                            "default": 0,
                        }
                    },
                    "additionalProperties": False,
                },
                handler=self._screen,
            ),
            Tool(
                name="context.active_window",
                description="Get the currently active window title and app.",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                handler=self._active_window,
            ),
            Tool(
                name="context.clipboard.read",
                description="Read current clipboard contents.",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                handler=self._clipboard_read,
            ),
            Tool(
                name="context.clipboard.write",
                description="Write text to clipboard.",
                parameters={
                    "type": "object",
                    "properties": {"text": {"type": "string", "description": "Text to write"}},
                    "required": ["text"],
                    "additionalProperties": False,
                },
                handler=self._clipboard_write,
            ),
            Tool(
                name="context.clipboard.history",
                description="Get recent clipboard history entries.",
                parameters={
                    "type": "object",
                    "properties": {"limit": {"type": "integer", "description": "Max entries", "default": 20}},
                    "additionalProperties": False,
                },
                handler=self._clipboard_history,
            ),
            Tool(
                name="context.all",
                description="Capture all context sources (screen, active window, clipboard).",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                handler=self._all,
            ),
        ]

    async def _screen(self, monitor: int = 0) -> dict[str, Any]:
        return get_context_provider().get_screen()

    async def _active_window(self) -> dict[str, Any]:
        return get_context_provider().get_active_window() or {"status": "none"}

    async def _clipboard_read(self) -> dict[str, Any]:
        return {"content": get_context_provider().get_clipboard()}

    async def _clipboard_write(self, text: str) -> dict[str, Any]:
        get_context_provider().set_clipboard(text)
        return {"status": "ok"}

    async def _clipboard_history(self, limit: int = 20) -> dict[str, Any]:
        return {"history": get_context_provider().get_clipboard_history(limit=limit)}

    async def _all(self) -> dict[str, Any]:
        return get_context_provider().capture_all()
