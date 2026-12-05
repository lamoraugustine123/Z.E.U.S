"""Application launch/control operations (cross-platform stubs)."""

from __future__ import annotations

import platform
import subprocess
from typing import Any


def list_running() -> list[dict[str, Any]]:
    system = platform.system()
    if system == "Darwin":
        return _list_macos()
    if system == "Windows":
        return _list_windows()
    return _list_linux()


def _list_linux() -> list[dict[str, Any]]:
    try:
        out = subprocess.check_output(["ps", "-eo", "pid,comm"], text=True)
        apps = []
        for line in out.strip().splitlines()[1:]:
            parts = line.strip().split(None, 1)
            if len(parts) == 2:
                apps.append({"pid": int(parts[0]), "name": parts[1]})
        return apps
    except Exception:
        return []


def _list_macos() -> list[dict[str, Any]]:
    return []


def _list_windows() -> list[dict[str, Any]]:
    return []


def launch(app: str) -> dict[str, Any]:
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.Popen(["open", "-a", app])
        elif system == "Windows":
            subprocess.Popen(["start", app], shell=True)
        else:
            subprocess.Popen([app])
        return {"status": "launched", "app": app}
    except Exception as exc:
        return {"status": "error", "app": app, "error": str(exc)}


def focus(app: str) -> dict[str, Any]:
    return {"status": "not_implemented", "app": app}


def close(app: str) -> dict[str, Any]:
    return {"status": "not_implemented", "app": app}
