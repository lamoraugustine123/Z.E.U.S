"""Built-in code_assistant plugin: code analysis, generation, refactoring."""

from __future__ import annotations

from typing import Any

from zeus.plugins.base import Tool, ZeusPlugin


class CodeAssistantPlugin(ZeusPlugin):
    name = "code_assistant"
    version = "0.1.0"
    description = "Analyze, generate, and refactor code"
    capabilities: list[str] = ["filesystem.read"]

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
            )
        ]

    def _analyze(self, path: str) -> dict[str, Any]:
        try:
            with open(path, "r", encoding="utf-8") as f:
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
