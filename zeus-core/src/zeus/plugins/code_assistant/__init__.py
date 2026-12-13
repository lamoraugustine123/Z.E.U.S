"""Built-in code_assistant plugin: code analysis, generation, refactoring."""

from __future__ import annotations

import asyncio
import difflib
from typing import Any

from zeus.codebase import get_codebase_root, resolve_in_root, run_checks
from zeus.plugins.base import Tool, ZeusPlugin


class CodeAssistantPlugin(ZeusPlugin):
    name = "code_assistant"
    version = "0.1.0"
    description = "Analyze, generate, and refactor code"
    capabilities: list[str] = ["filesystem.read", "code.edit"]

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="code.analyze",
                description="Analyze a source file and return a summary (language, functions, classes, TODOs).",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Source file path to analyze",
                        }
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
                handler=self._analyze,
            ),
            Tool(
                name="code.edit",
                description=(
                    "Make a targeted replacement in a ZEUS source file: old_text must occur "
                    "exactly once. Confined to the ZEUS repo; returns a unified diff and runs "
                    "a post-edit check (pytest for .py, tsc --noEmit for .ts/.tsx)."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Repo-relative or absolute path inside the ZEUS repo",
                        },
                        "old_text": {
                            "type": "string",
                            "description": "Exact existing text to replace (must occur exactly once)",
                        },
                        "new_text": {
                            "type": "string",
                            "description": "Replacement text",
                        },
                    },
                    "required": ["path", "old_text", "new_text"],
                    "additionalProperties": False,
                },
                capability="code.edit",
                handler=self._edit,
            ),
        ]

    async def _analyze(self, path: str) -> dict[str, Any]:
        try:
            resolved = resolve_in_root(path, root=get_codebase_root())
        except PermissionError as exc:
            return {"error": str(exc)}
        try:
            with open(resolved, "r", encoding="utf-8") as f:
                source = f.read()
        except Exception as exc:
            return {"error": str(exc)}
        lines = source.splitlines()
        functions = [l.strip() for l in lines if l.strip().startswith("def ")]
        classes = [l.strip() for l in lines if l.strip().startswith("class ")]
        todos = [l.strip() for l in lines if "TODO" in l or "FIXME" in l]
        return {
            "path": path,
            "lines": len(lines),
            "functions": functions,
            "classes": classes,
            "todos": todos,
        }

    async def _edit(self, path: str, old_text: str, new_text: str) -> dict[str, Any]:
        root = get_codebase_root()
        try:
            resolved = resolve_in_root(path, root=root)
        except PermissionError as exc:
            return {"error": str(exc)}
        if not old_text:
            return {"error": "old_text must not be empty; no change made", "occurrences": 0}
        if not resolved.is_file():
            return {"error": f"Not found: {path}"}
        try:
            content = resolved.read_text(encoding="utf-8")
        except Exception as exc:
            return {"error": str(exc)}

        occurrences = content.count(old_text)
        if occurrences != 1:
            return {
                "error": (
                    f"old_text occurs {occurrences} times in {path} "
                    "(expected exactly 1); no change made"
                ),
                "occurrences": occurrences,
            }

        new_content = content.replace(old_text, new_text, 1)
        try:
            rel_path = resolved.relative_to(root)
        except ValueError:
            rel_path = resolved
        diff = "".join(
            difflib.unified_diff(
                content.splitlines(keepends=True),
                new_content.splitlines(keepends=True),
                fromfile=str(rel_path),
                tofile=str(rel_path),
            )
        )
        try:
            resolved.write_text(new_content, encoding="utf-8")
        except Exception as exc:
            return {"error": str(exc)}

        check = await asyncio.to_thread(run_checks, root, resolved)
        return {"status": "ok", "path": str(rel_path), "diff": diff, "check": check}
