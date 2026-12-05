"""Built-in system_info plugin: CPU, memory, disk, network, battery."""

from __future__ import annotations

import platform
import shutil
from typing import Any

from zeus.plugins.base import Tool, ZeusPlugin


class SystemInfoPlugin(ZeusPlugin):
    name = "system_info"
    version = "0.1.0"
    description = "Reports system information (CPU, memory, disk, battery)"
    capabilities: list[str] = []

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="system_info.get",
                description="Get system information such as platform, CPU, memory, disk, and battery.",
                parameters={
                    "type": "object",
                    "properties": {
                        "detail": {
                            "type": "string",
                            "enum": ["summary", "full"],
                            "description": "Level of detail",
                            "default": "summary",
                        }
                    },
                    "additionalProperties": False,
                },
                handler=self._get_info,
            )
        ]

    def _get_info(self, detail: str = "summary") -> dict[str, Any]:
        info: dict[str, Any] = {
            "platform": platform.system(),
            "platform_release": platform.release(),
            "platform_version": platform.version(),
            "architecture": platform.machine(),
            "hostname": platform.node(),
            "processor": platform.processor(),
        }
        if detail == "full":
            total, used, free = shutil.disk_usage("/")
            info["disk"] = {"total": total, "used": used, "free": free}
            try:
                import psutil  # type: ignore

                info["cpu_percent"] = psutil.cpu_percent(interval=0.1)
                mem = psutil.virtual_memory()
                info["memory"] = {
                    "total": mem.total,
                    "available": mem.available,
                    "percent": mem.percent,
                }
                batt = psutil.sensors_battery()
                if batt is not None:
                    info["battery"] = {
                        "percent": batt.percent,
                        "plugged_in": batt.power_plugged,
                    }
            except ImportError:
                info["memory"] = None
                info["cpu_percent"] = None
        return info
