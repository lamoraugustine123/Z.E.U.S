"""Plugin discovery and loading manager."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from zeus.plugins.base import ZeusPlugin


class PluginManager:
    def __init__(self) -> None:
        self._plugins: dict[str, ZeusPlugin] = {}
        self._enabled: set[str] = set()

    def register(self, plugin: ZeusPlugin, enabled: bool = True) -> None:
        self._plugins[plugin.name] = plugin
        plugin.initialize()
        if enabled:
            self._enabled.add(plugin.name)

    def load_builtin(self, module_path: str, class_name: str, enabled: bool = True) -> None:
        try:
            mod = import_module(module_path)
            cls = getattr(mod, class_name)
            plugin = cls()
            self.register(plugin, enabled=enabled)
        except Exception as exc:
            # Log but do not crash the service on bad plugin
            print(f"Failed to load plugin {module_path}.{class_name}: {exc}")

    def get(self, name: str) -> ZeusPlugin | None:
        return self._plugins.get(name)

    def list(self) -> list[str]:
        return list(self._plugins.keys())

    def enabled(self) -> list[str]:
        return sorted(self._enabled)

    def enable(self, name: str) -> None:
        plugin = self._plugins.get(name)
        if plugin and name not in self._enabled:
            plugin.initialize()
            self._enabled.add(name)

    def disable(self, name: str) -> None:
        plugin = self._plugins.get(name)
        if plugin:
            plugin.shutdown()
            self._enabled.discard(name)

    def get_all_tools(self) -> list[Any]:
        tools = []
        for name in self._enabled:
            plugin = self._plugins[name]
            try:
                tools.extend(plugin.get_tools())
            except Exception:
                continue
        return tools

    def shutdown_all(self) -> None:
        for plugin in self._plugins.values():
            try:
                plugin.shutdown()
            except Exception:
                pass
        self._plugins.clear()
        self._enabled.clear()
