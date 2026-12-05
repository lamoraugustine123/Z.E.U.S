"""Clipboard read/write operations (cross-platform stubs)."""

from __future__ import annotations

from typing import Any


def read() -> str:
    return ""


def write(text: str) -> None:
    pass


def history() -> list[dict[str, Any]]:
    return []
