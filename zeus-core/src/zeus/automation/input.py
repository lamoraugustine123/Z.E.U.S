"""Keyboard/mouse simulation operations (cross-platform stubs)."""

from __future__ import annotations

from typing import Any


def type_text(text: str) -> dict[str, Any]:
    return {"status": "not_implemented"}


def press_key(key: str) -> dict[str, Any]:
    return {"status": "not_implemented", "key": key}


def click(x: int, y: int) -> dict[str, Any]:
    return {"status": "not_implemented", "x": x, "y": y}
