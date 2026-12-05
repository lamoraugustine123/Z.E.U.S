"""Clipboard history context provider (SQLite-backed)."""

from __future__ import annotations

from typing import Any


def recent(limit: int = 20) -> list[dict[str, Any]]:
    return []
