"""Obsidian vault (filesystem) plugin."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from zeus.config import get_settings
from zeus.plugins.base import Tool, ZeusPlugin


def _vault_root() -> Path | None:
    settings = get_settings()
    vp = getattr(settings.obsidian, "vault_path", None) if hasattr(settings, "obsidian") else None
    if not vp:
        vp = os.environ.get("ZEUS_OBSIDIAN_VAULT")
    if not vp:
        return None
    return Path(vp).expanduser().resolve()


def _resolve(vault: Path, rel: str) -> Path | None:
    candidate = (vault / rel).resolve()
    try:
        candidate.relative_to(vault)
    except ValueError:
        return None
    return candidate


def _ensure_md(path: Path) -> Path:
    if path.suffix.lower() != ".md":
        path = path.with_suffix(".md")
    return path


class ObsidianPlugin(ZeusPlugin):
    name = "obsidian"
    version = "0.1.0"
    description = "Read/write/search Obsidian vault notes"
    capabilities: list[str] = ["obsidian.read", "obsidian.write"]

    def get_tools(self) -> list[Tool]:
        return [
            Tool(name="obsidian.note.read", description="Read a note.", parameters={"type":"object","properties":{"path":{"type":"string"}},"required":["path"],"additionalProperties":False}, handler=self._read),
            Tool(name="obsidian.note.write", description="Write a note.", parameters={"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"],"additionalProperties":False}, handler=self._write),
            Tool(name="obsidian.note.append", description="Append to a note.", parameters={"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"],"additionalProperties":False}, handler=self._append),
            Tool(name="obsidian.note.list", description="List notes.", parameters={"type":"object","properties":{"folder":{"type":"string","default":""},"recursive":{"type":"boolean","default":True}},"additionalProperties":False}, handler=self._list),
            Tool(name="obsidian.note.search", description="Search notes.", parameters={"type":"object","properties":{"query":{"type":"string"}},"required":["query"],"additionalProperties":False}, handler=self._search),
            Tool(name="obsidian.tags", description="List tags.", parameters={"type":"object","properties":{},"required":[],"additionalProperties":False}, handler=self._tags),
        ]

    def _vault(self) -> Path | None:
        v = _vault_root()
        if v is None or not v.exists():
            return None
        return v

    def _read(self, path: str) -> dict[str, Any]:
        v = self._vault()
        if v is None:
            return {"error": "vault not configured"}
        p = _resolve(v, path)
        if p is None:
            return {"error": "path outside vault"}
        p = _ensure_md(p)
        if not p.exists() or p.is_dir():
            return {"error": f"note not found: {path}"}
        try:
            return {"content": p.read_text(encoding="utf-8")}
        except Exception as exc:
            return {"error": str(exc)}

    def _write(self, path: str, content: str) -> dict[str, Any]:
        v = self._vault()
        if v is None:
            return {"error": "vault not configured"}
        p = _resolve(v, path)
        if p is None:
            return {"error": "path outside vault"}
        p = _ensure_md(p)
        if p.exists() and p.is_dir():
            return {"error": "cannot write directory"}
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            return {"status": "ok", "path": str(p.relative_to(v))}
        except Exception as exc:
            return {"error": str(exc)}

    def _append(self, path: str, content: str) -> dict[str, Any]:
        v = self._vault()
        if v is None:
            return {"error": "vault not configured"}
        p = _resolve(v, path)
        if p is None:
            return {"error": "path outside vault"}
        p = _ensure_md(p)
        if p.exists() and p.is_dir():
            return {"error": "cannot append to directory"}
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            existing = p.read_text(encoding="utf-8") if p.exists() else ""
            p.write_text(existing + content, encoding="utf-8")
            return {"status": "ok", "path": str(p.relative_to(v))}
        except Exception as exc:
            return {"error": str(exc)}

    def _list(self, folder: str = "", recursive: bool = True) -> dict[str, Any]:
        v = self._vault()
        if v is None:
            return {"error": "vault not configured"}
        p = _resolve(v, folder or "")
        if p is None:
            return {"error": "path outside vault"}
        if not p.exists():
            return {"error": "folder not found"}
        entries = []
        it = p.rglob("*.md") if recursive else p.glob("*.md")
        for e in it:
            try:
                e.relative_to(v)
            except ValueError:
                continue
            entries.append(str(e.relative_to(v)))
        return {"notes": sorted(entries)}

    def _search(self, query: str) -> dict[str, Any]:
        v = self._vault()
        if v is None:
            return {"error": "vault not configured"}
        hits = []
        for p in v.rglob("*.md"):
            try:
                text = p.read_text(encoding="utf-8")
            except Exception:
                continue
            if query.lower() in text.lower():
                hits.append(str(p.relative_to(v)))
        return {"matches": sorted(hits)}

    def _tags(self) -> dict[str, Any]:
        v = self._vault()
        if v is None:
            return {"error": "vault not configured"}
        tags = set()
        for p in v.rglob("*.md"):
            try:
                text = p.read_text(encoding="utf-8")
            except Exception:
                continue
            for m in re.finditer(r"(?<!\w)#([A-Za-z0-9_/-]+)", text):
                tags.add(m.group(1))
        return {"tags": sorted(tags)}
