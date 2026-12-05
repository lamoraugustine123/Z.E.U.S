"""Clipboard history context provider (SQLite-backed)."""

from __future__ import annotations

import time
from typing import Any

import pyperclip

from zeus.database import get_database


def read() -> str:
    """Read current clipboard contents."""
    try:
        return pyperclip.paste()
    except Exception:
        return ""


def write(text: str) -> None:
    """Write text to clipboard."""
    try:
        pyperclip.copy(text)
    except Exception:
        pass


def recent(limit: int = 20) -> list[dict[str, Any]]:
    """Get recent clipboard history entries."""
    db = get_database()
    rows = db.fetchall(
        "SELECT content, timestamp FROM clipboard_history "
        "ORDER BY timestamp DESC LIMIT ?",
        (limit,),
    )
    return [dict(r) for r in rows]


def add(content: str) -> None:
    """Add an entry to clipboard history (deduplicates consecutive duplicates)."""
    if not content:
        return
    db = get_database()
    last = db.fetchone(
        "SELECT content FROM clipboard_history ORDER BY timestamp DESC LIMIT 1"
    )
    if last and last["content"] == content:
        return
    db.execute(
        "INSERT INTO clipboard_history (content, timestamp) VALUES (?, datetime('now'))",
        (content,),
    )


def clear() -> None:
    """Clear clipboard history."""
    db = get_database()
    db.execute("DELETE FROM clipboard_history")
