"""SQLite database layer for conversation history, settings, and automation logs."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from zeus.config import get_settings


SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT NOT NULL DEFAULT 'Untitled',
    model_used    TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role            TEXT NOT NULL CHECK(role IN ('user','assistant','system','tool')),
    content         TEXT NOT NULL,
    timestamp       TEXT NOT NULL DEFAULT (datetime('now')),
    metadata        TEXT,  -- JSON: tool calls, token usage, model info
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS plugin_configs (
    plugin_name   TEXT PRIMARY KEY,
    config_json   TEXT NOT NULL,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS automation_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    action      TEXT NOT NULL,
    target      TEXT,
    result      TEXT,
    success     INTEGER NOT NULL DEFAULT 1,
    timestamp   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS clipboard_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    content     TEXT NOT NULL,
    timestamp   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp);
CREATE INDEX IF NOT EXISTS idx_automation_logs_timestamp ON automation_logs(timestamp);
CREATE INDEX IF NOT EXISTS idx_clipboard_history_timestamp ON clipboard_history(timestamp);
"""


class Database:
    def __init__(self, path: str | Path | None = None) -> None:
        settings = get_settings()
        self.path = Path(path or settings.database.path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self.connect() as conn:
            return conn.execute(sql, params)

    def executemany(self, sql: str, params: list[tuple]) -> sqlite3.Cursor:
        with self.connect() as conn:
            return conn.executemany(sql, params)

    def fetchone(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self.connect() as conn:
            return conn.execute(sql, params).fetchone()

    def fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.connect() as conn:
            return conn.execute(sql, params).fetchall()

    def create_conversation(self, title: str = "Untitled", model_used: str | None = None) -> int:
        cur = self.execute(
            "INSERT INTO conversations (title, model_used) VALUES (?, ?)",
            (title, model_used),
        )
        return int(cur.lastrowid)

    def get_conversation(self, conversation_id: int) -> sqlite3.Row | None:
        return self.fetchone("SELECT * FROM conversations WHERE id = ?", (conversation_id,))

    def list_conversations(self, limit: int = 50) -> list[sqlite3.Row]:
        return self.fetchall(
            "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?", (limit,)
        )

    def add_message(
        self,
        conversation_id: int,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> int:
        import json

        cur = self.execute(
            "INSERT INTO messages (conversation_id, role, content, metadata) VALUES (?, ?, ?, ?)",
            (
                conversation_id,
                role,
                content,
                json.dumps(metadata) if metadata is not None else None,
            ),
        )
        self.execute(
            "UPDATE conversations SET updated_at = datetime('now') WHERE id = ?",
            (conversation_id,),
        )
        return int(cur.lastrowid)

    def get_messages(self, conversation_id: int) -> list[sqlite3.Row]:
        return self.fetchall(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY timestamp ASC",
            (conversation_id,),
        )

    def get_recent_messages(self, conversation_id: int, limit: int = 20) -> list[sqlite3.Row]:
        """Get recent messages for context window management."""
        return self.fetchall(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY timestamp DESC LIMIT ?",
            (conversation_id, limit),
        )

    def get_message_count(self, conversation_id: int) -> int:
        """Get total message count for a conversation."""
        row = self.fetchone(
            "SELECT COUNT(*) as count FROM messages WHERE conversation_id = ?",
            (conversation_id,),
        )
        return row["count"] if row else 0

    def add_summary(self, conversation_id: int, summary: str, model: str | None = None) -> int:
        """Add a conversation summary as a system message."""
        import json
        metadata = {"type": "summary", "model": model}
        cur = self.execute(
            "INSERT INTO messages (conversation_id, role, content, metadata) VALUES (?, ?, ?, ?)",
            (conversation_id, "system", f"[Conversation Summary]: {summary}", json.dumps(metadata)),
        )
        return int(cur.lastrowid)

    def log_automation(
        self, action: str, target: str | None = None, result: str | None = None, success: bool = True
    ) -> None:
        self.execute(
            "INSERT INTO automation_logs (action, target, result, success) VALUES (?, ?, ?, ?)",
            (action, target, result, 1 if success else 0),
        )

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.fetchone("SELECT value FROM settings WHERE key = ?", (key,))
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = datetime('now')",
            (key, value),
        )

    def get_plugin_config(self, plugin_name: str) -> dict[str, Any] | None:
        import json

        row = self.fetchone(
            "SELECT config_json FROM plugin_configs WHERE plugin_name = ?", (plugin_name,)
        )
        return json.loads(row["config_json"]) if row else None

    def set_plugin_config(self, plugin_name: str, config: dict[str, Any]) -> None:
        import json

        self.execute(
            "INSERT INTO plugin_configs (plugin_name, config_json) VALUES (?, ?) "
            "ON CONFLICT(plugin_name) DO UPDATE SET config_json = excluded.config_json, "
            "updated_at = datetime('now')",
            (plugin_name, json.dumps(config)),
        )


_db: Database | None = None


def get_database() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db
