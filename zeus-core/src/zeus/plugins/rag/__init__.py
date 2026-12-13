"""RAG (Retrieval-Augmented Generation) plugin: document indexing and semantic search."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
from pathlib import Path
from typing import Any

import httpx

from zeus.codebase import DENIED_DIR_NAMES, get_codebase_root, is_denied_path, resolve_in_root
from zeus.config import get_settings
from zeus.plugins.base import Tool, ZeusPlugin

logger = logging.getLogger("zeus.plugins.rag")


class RAGPlugin(ZeusPlugin):
    name = "rag"
    version = "0.1.0"
    description = "Document indexing and semantic search for knowledge retrieval"
    capabilities: list[str] = []

    def __init__(self, config: dict[str, Any] | None = None):
        super().__init__(config)
        self.settings = get_settings()
        self.db_path = Path(self.settings.database.path).expanduser().parent / "rag.db"
        self._init_db()
        self._embedding_cache: dict[str, list[float]] = {}

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT UNIQUE NOT NULL,
                    content_hash TEXT NOT NULL,
                    title TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding BLOB,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);
            """)

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="rag.index",
                description="Index a file or directory for semantic search.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "File or directory path to index"},
                        "recursive": {"type": "boolean", "description": "Recursively index directories", "default": True},
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
                handler=self._index,
            ),
            Tool(
                name="rag.search",
                description="Search indexed documents semantically.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query"},
                        "top_k": {"type": "integer", "description": "Number of results", "default": 5},
                        "min_score": {"type": "number", "description": "Minimum similarity score (0-1)", "default": 0.3},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
                handler=self._search,
            ),
            Tool(
                name="rag.list",
                description="List indexed documents.",
                parameters={
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                },
                handler=self._list,
            ),
            Tool(
                name="rag.remove",
                description="Remove a document from the index.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Document path to remove"},
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
                handler=self._remove,
            ),
        ]

    def _chunk_text(self, text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
        """Split text into overlapping chunks."""
        chunks = []
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            chunk = text[start:end]
            chunks.append(chunk)
            if end == len(text):
                break
            start = end - overlap
        return chunks

    async def _get_embedding(self, text: str) -> list[float] | None:
        """Get embedding for text via Ollama."""
        cache_key = hashlib.md5(text.encode()).hexdigest()
        if cache_key in self._embedding_cache:
            return self._embedding_cache[cache_key]
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self.settings.ollama.host.rstrip('/')}/api/embeddings",
                    json={"model": self.settings.ollama.embed_model, "prompt": text},
                )
                resp.raise_for_status()
                embedding = resp.json().get("embedding", [])
                if embedding:
                    self._embedding_cache[cache_key] = embedding
                return embedding
        except Exception as exc:
            logger.warning("Failed to get embedding: %s", str(exc))
            return None

    def _cosine_similarity(self, a: list[float], b: list[float]) -> float:
        """Compute cosine similarity between two vectors."""
        if not a or not b or len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(y * y for y in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    async def _index(self, path: str, recursive: bool = True) -> dict[str, Any]:
        root = get_codebase_root()
        try:
            p = resolve_in_root(path, root=root)
        except PermissionError as exc:
            return {"error": str(exc)}
        if not p.exists():
            return {"error": f"Path not found: {path}"}

        files = []
        if p.is_file():
            files = [p]
        elif p.is_dir():
            if recursive:
                for dirpath, dirnames, filenames in os.walk(p):
                    current = Path(dirpath)
                    try:
                        rel_parts = current.relative_to(root).parts
                    except ValueError:
                        rel_parts = ()
                    dirnames[:] = [
                        d
                        for d in dirnames
                        if d not in DENIED_DIR_NAMES
                        and not (rel_parts[-1:] == ("src-tauri",) and d == "gen")
                    ]
                    files.extend(current / name for name in filenames)
            else:
                files = [f for f in p.iterdir() if f.is_file()]

        indexed = 0
        failed = 0
        for file_path in files:
            try:
                resolved_file = file_path.resolve()
                if not resolved_file.is_relative_to(root) or is_denied_path(resolved_file, root):
                    continue
                file_path = resolved_file
                # Read file content
                if file_path.suffix in {".py", ".js", ".ts", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".html", ".css", ".scss", ".vue", ".jsx", ".tsx", ".rs", ".go", ".java", ".cpp", ".c", ".h", ".hpp"}:
                    content = file_path.read_text(encoding="utf-8", errors="ignore")
                else:
                    continue  # Skip binary files

                if not content.strip():
                    continue

                content_hash = hashlib.md5(content.encode()).hexdigest()

                with sqlite3.connect(str(self.db_path)) as conn:
                    # Check if already indexed with same content
                    existing = conn.execute(
                        "SELECT id FROM documents WHERE path = ? AND content_hash = ?",
                        (str(file_path), content_hash)
                    ).fetchone()
                    if existing:
                        continue

                    # Insert or update document
                    cur = conn.execute(
                        "INSERT OR REPLACE INTO documents (path, content_hash, title) VALUES (?, ?, ?)",
                        (str(file_path), content_hash, file_path.name)
                    )
                    doc_id = cur.lastrowid

                    # Chunk and embed
                    chunks = self._chunk_text(content)
                    for i, chunk in enumerate(chunks):
                        embedding = await self._get_embedding(chunk)
                        embedding_blob = json.dumps(embedding).encode() if embedding else None
                        conn.execute(
                            "INSERT INTO chunks (document_id, chunk_index, content, embedding) VALUES (?, ?, ?, ?)",
                            (doc_id, i, chunk, embedding_blob)
                        )
                indexed += 1
            except Exception as exc:
                logger.warning("Failed to index %s: %s", file_path, str(exc))
                failed += 1

        return {"indexed": indexed, "failed": failed, "total_files": len(files)}

    async def _search(self, query: str, top_k: int = 5, min_score: float = 0.3) -> dict[str, Any]:
        query_embedding = await self._get_embedding(query)
        if not query_embedding:
            return {"error": "Failed to generate query embedding", "results": []}

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            chunks = conn.execute("""
                SELECT c.content, c.chunk_index, c.embedding, d.path, d.title
                FROM chunks c
                JOIN documents d ON c.document_id = d.id
                WHERE c.embedding IS NOT NULL
            """).fetchall()

        results = []
        for row in chunks:
            emb = row["embedding"]
            try:
                if isinstance(emb, bytes):
                    chunk_embedding = json.loads(emb.decode())
                elif isinstance(emb, str):
                    chunk_embedding = json.loads(emb)
                else:
                    continue
            except (json.JSONDecodeError, TypeError):
                continue
            score = self._cosine_similarity(query_embedding, chunk_embedding)
            if score >= min_score:
                results.append({
                    "content": row["content"],
                    "path": row["path"],
                    "title": row["title"],
                    "chunk_index": row["chunk_index"],
                    "score": round(score, 3),
                })

        results.sort(key=lambda x: x["score"], reverse=True)
        return {"query": query, "results": results[:top_k], "count": len(results[:top_k])}

    async def _list(self) -> dict[str, Any]:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            docs = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        return {"documents": [dict(d) for d in docs], "count": len(docs)}

    async def _remove(self, path: str) -> dict[str, Any]:
        p = str(Path(path).expanduser())
        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.execute("DELETE FROM documents WHERE path = ?", (p,))
            deleted = cur.rowcount
        return {"deleted": deleted, "path": p}