"""Built-in file_operations plugin: search, read, write, organize files."""

from __future__ import annotations

from typing import Any

from zeus.automation.filesystem import read_text, write_text, list_dir, exists
from zeus.plugins.base import Tool, ZeusPlugin


class FileOperationsPlugin(ZeusPlugin):
    name = "file_operations"
    version = "0.1.0"
    description = "Search, read, write, and list files"
    capabilities: list[str] = ["filesystem.read", "filesystem.write"]

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="file.read",
                description="Read the contents of a text file.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "File path to read"}
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
                handler=self._read,
            ),
            Tool(
                name="file.write",
                description="Write content to a file (creates parent directories).",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "File path to write"},
                        "content": {"type": "string", "description": "Content to write"},
                    },
                    "required": ["path", "content"],
                    "additionalProperties": False,
                },
                handler=self._write,
            ),
            Tool(
                name="file.list",
                description="List files in a directory.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Directory path",
                            "default": ".",
                        },
                        "recursive": {
                            "type": "boolean",
                            "description": "Recursively list subdirectories",
                            "default": False,
                        },
                    },
                    "additionalProperties": False,
                },
                handler=self._list,
            ),
        ]

    def _read(self, path: str) -> dict[str, Any]:
        if not exists(path):
            return {"error": f"File not found: {path}"}
        try:
            return {"content": read_text(path)}
        except Exception as exc:
            return {"error": str(exc)}

    def _write(self, path: str, content: str) -> dict[str, Any]:
        try:
            write_text(path, content)
            return {"status": "ok", "path": path}
        except Exception as exc:
            return {"error": str(exc)}

    def _list(self, path: str = ".", recursive: bool = False) -> dict[str, Any]:
        try:
            return {"entries": list_dir(path, recursive=recursive)}
        except Exception as exc:
            return {"error": str(exc)}
