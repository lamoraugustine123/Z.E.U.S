"""Context provider aggregator: screen, active window, clipboard history."""

from __future__ import annotations

from typing import Any

from zeus.context.active_window import get_active_window, list_windows as _list_windows
from zeus.context.clipboard_hist import add as cb_add, read as cb_read, recent as cb_recent, write as cb_write
from zeus.context.screen import capture_screen, list_monitors


class ContextProvider:
    """Aggregates context from screen, active window, and clipboard history."""

    def __init__(self) -> None:
        self._screen_enabled = True
        self._window_enabled = True
        self._clipboard_enabled = True

    def capture_all(self) -> dict[str, Any]:
        """Capture all available context sources."""
        return {
            "screen": capture_screen(),
            "active_window": get_active_window(),
            "clipboard": cb_read(),
            "clipboard_history": cb_recent(limit=10),
            "monitors": list_monitors(),
        }

    def get_screen(self) -> dict[str, Any]:
        return capture_screen()

    def get_active_window(self) -> dict[str, Any] | None:
        return get_active_window()

    def get_clipboard(self) -> str:
        return cb_read()

    def get_clipboard_history(self, limit: int = 20) -> list[dict[str, Any]]:
        return cb_recent(limit=limit)

    def set_clipboard(self, text: str) -> None:
        cb_write(text)
        cb_add(text)

    def list_windows(self) -> list[dict[str, Any]]:
        return _list_windows()

    def list_monitors(self) -> list[dict[str, Any]]:
        return list_monitors()

    def to_context_string(self) -> str:
        """Produce a human-readable context summary for the LLM."""
        parts: list[str] = []

        win = self.get_active_window()
        if win:
            parts.append(f"Active window: {win.get('title', 'unknown')}")

        clip = self.get_clipboard()
        if clip:
            parts.append(f"Clipboard: {clip[:200]}")

        screen = self.get_screen()
        if screen.get("width"):
            parts.append(
                f"Screen: {screen['width']}x{screen['height']} (monitor {screen.get('monitor', 0)})"
            )

        return " | ".join(parts) if parts else "No context available"

    def enable_screen(self, enabled: bool = True) -> None:
        self._screen_enabled = enabled

    def enable_window(self, enabled: bool = True) -> None:
        self._window_enabled = enabled

    def enable_clipboard(self, enabled: bool = True) -> None:
        self._clipboard_enabled = enabled


_provider: ContextProvider | None = None


def get_context_provider() -> ContextProvider:
    global _provider
    if _provider is None:
        _provider = ContextProvider()
    return _provider
