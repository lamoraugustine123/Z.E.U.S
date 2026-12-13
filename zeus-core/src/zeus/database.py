"""SQLite database layer for conversation history, settings, and automation logs."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from zeus.config import get_settings


def _derive_title(content: str, max_len: int = 52) -> str:
    """Derive a concise, professional conversation title from the first user message."""
    text = " ".join((content or "").split()).strip()
    if not text:
        return ""
    # Prefer the first sentence/clause when it is reasonably descriptive.
    for sep in (". ", "? ", "! ", " — ", " - "):
        head = text.split(sep)[0].strip()
        if 12 <= len(head) <= max_len:
            text = head
            break
    if len(text) > max_len:
        cut = text[:max_len]
        last_space = cut.rfind(" ")
        if last_space >= 20:
            cut = cut[:last_space]
        text = cut.strip()
    text = text.rstrip(" ,.;:?\"'")
    if text:
        text = text[0].upper() + text[1:]
    return text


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

CREATE TABLE IF NOT EXISTS image_jobs (
    id              TEXT PRIMARY KEY,
    prompt          TEXT NOT NULL,
    enhanced_prompt TEXT,
    provider        TEXT,
    model           TEXT,
    status          TEXT NOT NULL DEFAULT 'queued',  -- queued|running|completed|failed|cancelled
    progress        INTEGER NOT NULL DEFAULT 0,
    width           INTEGER,
    height          INTEGER,
    count           INTEGER NOT NULL DEFAULT 1,
    seed            INTEGER,
    source_image_id TEXT,
    settings_json   TEXT,
    error           TEXT,
    results_json    TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS image_library (
    id              TEXT PRIMARY KEY,
    job_id          TEXT,
    prompt          TEXT NOT NULL,
    enhanced_prompt TEXT,
    provider        TEXT,
    model           TEXT,
    width           INTEGER,
    height          INTEGER,
    ext             TEXT NOT NULL,
    file_path       TEXT NOT NULL,
    source_image_id TEXT,
    settings_json   TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS image_providers (
    id          TEXT PRIMARY KEY,
    entry_json  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS image_quota (
    provider    TEXT NOT NULL,
    day         TEXT NOT NULL,  -- YYYY-MM-DD (UTC)
    count       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (provider, day)
);

CREATE INDEX IF NOT EXISTS idx_image_library_created ON image_library(created_at);
CREATE INDEX IF NOT EXISTS idx_image_jobs_created ON image_jobs(created_at);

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
            """
            SELECT c.*,
                   (SELECT substr(content, 1, 90) FROM messages
                     WHERE conversation_id = c.id AND role = 'user'
                     ORDER BY timestamp ASC LIMIT 1) AS topic,
                   (SELECT COUNT(*) FROM messages
                     WHERE conversation_id = c.id) AS message_count
            FROM conversations c
            WHERE EXISTS (SELECT 1 FROM messages WHERE conversation_id = c.id)
            ORDER BY c.updated_at DESC LIMIT ?
            """,
            (limit,),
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
        if role == "user":
            self._auto_title_if_first(conversation_id, content)
        return int(cur.lastrowid)

    def _auto_title_if_first(self, conversation_id: int, content: str) -> None:
        """Give a conversation a professional title derived from its first user message."""
        row = self.fetchone(
            "SELECT title FROM conversations WHERE id = ?", (conversation_id,)
        )
        title = (row["title"] or "").strip() if row else ""
        if title and title.lower() not in ("new conversation", "untitled"):
            return
        count_row = self.fetchone(
            "SELECT COUNT(*) AS c FROM messages WHERE conversation_id = ? AND role = 'user'",
            (conversation_id,),
        )
        if not count_row or count_row["c"] != 1:
            return
        new_title = _derive_title(content)
        if new_title:
            self.execute(
                "UPDATE conversations SET title = ? WHERE id = ?",
                (new_title, conversation_id),
            )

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
