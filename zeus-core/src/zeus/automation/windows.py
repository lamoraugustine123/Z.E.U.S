"""Window management operations (cross-platform stubs)."""

from __future__ import annotations

from typing import Any


def list_windows() -> list[dict[str, Any]]:
    return []


def focus_window(title: str) -> dict[str, Any]:
    return {"status": "not_implemented", "title": title}


def get_active_window() -> dict[str, Any] | None:
    return None
