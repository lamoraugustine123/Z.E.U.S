"""Automation plugin: exposes system automation tools to the LLM with permission checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from zeus.automation.applications import close as apps_close, focus as apps_focus, launch as apps_launch, list_running as apps_list_running
from zeus.automation.clipboard import history as cb_history, read as cb_read, write as cb_write
from zeus.automation.filesystem import copy as fs_copy, delete as fs_delete, exists as fs_exists, list_dir as fs_list_dir, read_text as fs_read_text, write_text as fs_write_text
from zeus.automation.input import click as input_click, press_key as input_press_key, type_text as input_type_text
from zeus.automation.shell import run as shell_run
from zeus.automation.windows import focus_window as win_focus, get_active_window as win_get_active, list_windows as win_list
from zeus.codebase import get_codebase_root, resolve_general_path
from zeus.plugins.base import Tool, ZeusPlugin
from zeus.utils.security import CAPABILITIES, PermissionManager, get_permission_manager


class AutomationPlugin(ZeusPlugin):
    name = "automation"
    version = "0.1.0"
    description = "System automation: filesystem, apps, windows, clipboard, input, shell"
    capabilities: list[str] = list(CAPABILITIES)

    def __init__(self, config: dict[str, Any] | None = None):
        super().__init__(config)
        self._perm: PermissionManager | None = None

    @property
    def perm(self) -> PermissionManager:
        if self._perm is None:
            self._perm = get_permission_manager()
        return self._perm

    def get_tools(self) -> list[Tool]:
        return [
            # Filesystem
            Tool(
                name="fs.read",
                description="Read the contents of a text file (anywhere on the filesystem, except secret/credential paths).",
                parameters={
                    "type": "object",
                    "properties": {"path": {"type": "string", "description": "File path"}},
                    "required": ["path"],
                    "additionalProperties": False,
                },
                capability="filesystem.read",
                handler=self._fs_read,
            ),
            Tool(
                name="fs.write",
                description="Write content to a file (creates parent directories). Works anywhere on the filesystem except secret/credential paths.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "File path"},
                        "content": {"type": "string", "description": "Content to write"},
                    },
                    "required": ["path", "content"],
                    "additionalProperties": False,
                },
                capability="filesystem.write",
                handler=self._fs_write,
            ),
            Tool(
                name="fs.list",
                description="List files in a directory (anywhere on the filesystem, except secret/credential paths).",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Directory path", "default": "."},
                        "recursive": {"type": "boolean", "description": "Recursive", "default": False},
                    },
                    "additionalProperties": False,
                },
                capability="filesystem.read",
                handler=self._fs_list,
            ),
            Tool(
                name="fs.delete",
                description="Delete a file or directory.",
                parameters={
                    "type": "object",
                    "properties": {"path": {"type": "string", "description": "Path to delete"}},
                    "required": ["path"],
                    "additionalProperties": False,
                },
                capability="filesystem.delete",
                handler=self._fs_delete,
            ),
            Tool(
                name="fs.open",
                description="Open a file or directory in the default application (xdg-open on Linux).",
                parameters={
                    "type": "object",
                    "properties": {"path": {"type": "string", "description": "Path to open"}},
                    "required": ["path"],
                    "additionalProperties": False,
                },
                capability="apps.launch",
                handler=self._fs_open,
            ),
            # Apps
            Tool(
                name="apps.list",
                description="List running applications.",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                capability="apps.control",
                handler=self._apps_list,
            ),
            Tool(
                name="apps.launch",
                description="Launch an application with optional arguments.",
                parameters={
                    "type": "object",
                    "properties": {
                        "app": {"type": "string", "description": "App name or path"},
                        "args": {"type": "array", "items": {"type": "string"}, "description": "Command-line arguments", "default": []},
                    },
                    "required": ["app"],
                    "additionalProperties": False,
                },
                capability="apps.launch",
                handler=self._apps_launch,
            ),
            Tool(
                name="apps.focus",
                description="Focus a window by matching app name against window class/title (Hyprland).",
                parameters={
                    "type": "object",
                    "properties": {"app": {"type": "string", "description": "App name to match"}},
                    "required": ["app"],
                    "additionalProperties": False,
                },
                capability="apps.control",
                handler=self._apps_focus,
            ),
            Tool(
                name="apps.close",
                description="Close a window by matching app name against window class/title (Hyprland).",
                parameters={
                    "type": "object",
                    "properties": {"app": {"type": "string", "description": "App name to match"}},
                    "required": ["app"],
                    "additionalProperties": False,
                },
                capability="apps.control",
                handler=self._apps_close,
            ),
            # Windows
            Tool(
                name="windows.list",
                description="List open windows.",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                capability="windows.manage",
                handler=self._windows_list,
            ),
            Tool(
                name="windows.focus",
                description="Focus a window by title.",
                parameters={
                    "type": "object",
                    "properties": {"title": {"type": "string", "description": "Window title"}},
                    "required": ["title"],
                    "additionalProperties": False,
                },
                capability="windows.manage",
                handler=self._windows_focus,
            ),
            Tool(
                name="windows.active",
                description="Get the active window.",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                capability="windows.manage",
                handler=self._windows_active,
            ),
            # Clipboard
            Tool(
                name="clipboard.read",
                description="Read clipboard contents.",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                capability="clipboard.read",
                handler=self._cb_read,
            ),
            Tool(
                name="clipboard.write",
                description="Write text to clipboard.",
                parameters={
                    "type": "object",
                    "properties": {"text": {"type": "string", "description": "Text to write"}},
                    "required": ["text"],
                    "additionalProperties": False,
                },
                capability="clipboard.write",
                handler=self._cb_write,
            ),
            Tool(
                name="clipboard.history",
                description="Get clipboard history.",
                parameters={
                    "type": "object",
                    "properties": {"limit": {"type": "integer", "description": "Max items", "default": 20}},
                    "additionalProperties": False,
                },
                capability="clipboard.read",
                handler=self._cb_history,
            ),
            # Input
            Tool(
                name="input.type",
                description="Type text via keyboard simulation.",
                parameters={
                    "type": "object",
                    "properties": {"text": {"type": "string", "description": "Text to type"}},
                    "required": ["text"],
                    "additionalProperties": False,
                },
                capability="input.simulate",
                handler=self._input_type,
            ),
            Tool(
                name="input.key",
                description="Press a keyboard key.",
                parameters={
                    "type": "object",
                    "properties": {"key": {"type": "string", "description": "Key name"}},
                    "required": ["key"],
                    "additionalProperties": False,
                },
                capability="input.simulate",
                handler=self._input_key,
            ),
            Tool(
                name="input.click",
                description="Click at screen coordinates.",
                parameters={
                    "type": "object",
                    "properties": {
                        "x": {"type": "integer", "description": "X coordinate"},
                        "y": {"type": "integer", "description": "Y coordinate"},
                    },
                    "required": ["x", "y"],
                    "additionalProperties": False,
                },
                capability="input.simulate",
                handler=self._input_click,
            ),
            # Shell
            Tool(
                name="shell.run",
                description="Execute a shell command.",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "Shell command"},
                        "timeout": {"type": "number", "description": "Timeout seconds", "default": 30},
                    },
                    "required": ["command"],
                    "additionalProperties": False,
                },
                capability="shell.execute",
                handler=self._shell_run,
            ),
        ]

    # ---------- permission-aware handlers ----------

    async def _check(self, capability: str) -> dict[str, Any] | None:
        if not self.perm.check(capability):
            if self.perm.needs_prompt(capability):
                return {
                    "error": f"Permission required: {capability}",
                    "needs_prompt": True,
                    "capability": capability,
                    "description": CAPABILITY_DESCRIPTIONS.get(capability, ""),
                    "high_risk": capability in HIGH_RISK,
                    "previously_denied": self.perm.is_denied(capability),
                }
            return {"error": f"Permission denied: {capability}"}
        return None

    async def _fs_read(self, path: str) -> dict[str, Any]:
        perm_error = await self._check("filesystem.read")
        if perm_error:
            return perm_error
        try:
            resolved = resolve_general_path(path)
        except PermissionError as exc:
            return {"error": str(exc)}
        if not fs_exists(str(resolved)):
            return {"error": f"Not found: {path}"}
        try:
            return {"content": fs_read_text(str(resolved))}
        except Exception as exc:
            return {"error": str(exc)}

    async def _fs_write(self, path: str, content: str) -> dict[str, Any]:
        perm_error = await self._check("filesystem.write")
        if perm_error:
            return perm_error
        try:
            resolved = resolve_general_path(path)
        except PermissionError as exc:
            return {"error": str(exc)}
        try:
            fs_write_text(str(resolved), content)
            return {"status": "ok", "path": path}
        except Exception as exc:
            return {"error": str(exc)}

    async def _fs_list(self, path: str = ".", recursive: bool = False) -> dict[str, Any]:
        perm_error = await self._check("filesystem.read")
        if perm_error:
            return perm_error
        try:
            resolved = resolve_general_path(path)
        except PermissionError as exc:
            return {"error": str(exc)}
        try:
            return {"entries": fs_list_dir(str(resolved), recursive=recursive)}
        except Exception as exc:
            return {"error": str(exc)}

    async def _fs_delete(self, path: str) -> dict[str, Any]:
        perm_error = await self._check("filesystem.delete")
        if perm_error:
            return perm_error
        try:
            resolved = resolve_general_path(path)
        except PermissionError as exc:
            return {"error": str(exc)}
        if resolved == Path("/") or resolved == Path.home():
            return {"error": "Refusing to delete root or home directory"}
        try:
            fs_delete(str(resolved))
            return {"status": "ok", "path": path}
        except Exception as exc:
            return {"error": str(exc)}

    async def _fs_open(self, path: str) -> dict[str, Any]:
        perm_error = await self._check("apps.launch")
        if perm_error:
            return perm_error
        try:
            resolved = resolve_general_path(path)
        except PermissionError as exc:
            return {"error": str(exc)}
        import subprocess
        try:
            subprocess.Popen(["xdg-open", str(resolved)], start_new_session=True)
            return {"status": "ok", "path": path}
        except Exception as exc:
            return {"error": str(exc)}

    async def _apps_list(self) -> dict[str, Any]:
        perm_error = await self._check("apps.control")
        if perm_error:
            return perm_error
        try:
            return {"apps": apps_list_running()}
        except Exception as exc:
            return {"error": str(exc)}

    async def _apps_launch(self, app: str, args: list[str] | None = None) -> dict[str, Any]:
        perm_error = await self._check("apps.launch")
        if perm_error:
            return perm_error
        try:
            return apps_launch(app, args)
        except Exception as exc:
            return {"error": str(exc)}

    async def _apps_focus(self, app: str) -> dict[str, Any]:
        perm_error = await self._check("apps.control")
        if perm_error:
            return perm_error
        try:
            return apps_focus(app)
        except Exception as exc:
            return {"error": str(exc)}

    async def _apps_close(self, app: str) -> dict[str, Any]:
        perm_error = await self._check("apps.control")
        if perm_error:
            return perm_error
        try:
            return apps_close(app)
        except Exception as exc:
            return {"error": str(exc)}

    async def _windows_list(self) -> dict[str, Any]:
        perm_error = await self._check("windows.manage")
        if perm_error:
            return perm_error
        try:
            return {"windows": win_list()}
        except Exception as exc:
            return {"error": str(exc)}

    async def _windows_focus(self, title: str) -> dict[str, Any]:
        perm_error = await self._check("windows.manage")
        if perm_error:
            return perm_error
        try:
            return win_focus(title)
        except Exception as exc:
            return {"error": str(exc)}

    async def _windows_active(self) -> dict[str, Any]:
        perm_error = await self._check("windows.manage")
        if perm_error:
            return perm_error
        try:
            return win_get_active() or {"status": "none"}
        except Exception as exc:
            return {"error": str(exc)}

    async def _cb_read(self) -> dict[str, Any]:
        perm_error = await self._check("clipboard.read")
        if perm_error:
            return perm_error
        try:
            return {"content": cb_read()}
        except Exception as exc:
            return {"error": str(exc)}

    async def _cb_write(self, text: str) -> dict[str, Any]:
        perm_error = await self._check("clipboard.write")
        if perm_error:
            return perm_error
        try:
            cb_write(text)
            return {"status": "ok"}
        except Exception as exc:
            return {"error": str(exc)}

    async def _cb_history(self, limit: int = 20) -> dict[str, Any]:
        perm_error = await self._check("clipboard.read")
        if perm_error:
            return perm_error
        try:
            return {"history": cb_history()[:limit]}
        except Exception as exc:
            return {"error": str(exc)}

    async def _input_type(self, text: str) -> dict[str, Any]:
        perm_error = await self._check("input.simulate")
        if perm_error:
            return perm_error
        try:
            return input_type_text(text)
        except Exception as exc:
            return {"error": str(exc)}

    async def _input_key(self, key: str) -> dict[str, Any]:
        perm_error = await self._check("input.simulate")
        if perm_error:
            return perm_error
        try:
            return input_press_key(key)
        except Exception as exc:
            return {"error": str(exc)}

    async def _input_click(self, x: int, y: int) -> dict[str, Any]:
        perm_error = await self._check("input.simulate")
        if perm_error:
            return perm_error
        try:
            return input_click(x, y)
        except Exception as exc:
            return {"error": str(exc)}

    async def _shell_run(self, command: str, timeout: float = 30.0) -> dict[str, Any]:
        perm_error = await self._check("shell.execute")
        if perm_error:
            return perm_error
        try:
            return shell_run(command, timeout=timeout)
        except Exception as exc:
            return {"error": str(exc)}
