"""Application launch/control operations (cross-platform)."""

from __future__ import annotations

import platform
import shutil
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


def launch(app: str, args: list[str] | None = None) -> dict[str, Any]:
    system = platform.system()
    try:
        # Resolve executable if no path separator
        if "/" not in app and "\\" not in app:
            resolved = shutil.which(app)
            if resolved is None:
                return {"status": "error", "app": app, "error": f"Executable not found: {app}"}
            exe = resolved
        else:
            exe = app
        cmd = [exe]
        if args:
            cmd.extend(args)
        if system == "Darwin":
            # On macOS, use 'open -a' for app bundles, but direct exec for binaries
            if app.endswith(".app") or "/" not in app:
                subprocess.Popen(["open", "-a", app] + (args or []))
            else:
                subprocess.Popen(cmd, start_new_session=True)
        elif system == "Windows":
            subprocess.Popen(cmd, shell=True)
        else:
            subprocess.Popen(cmd, start_new_session=True)
        return {"status": "launched", "app": app, "args": args or []}
    except Exception as exc:
        return {"status": "error", "app": app, "error": str(exc)}


def focus(app: str) -> dict[str, Any]:
    """Focus a window matching the app name (substring match on class/title)."""
    system = platform.system()
    if system != "Linux":
        return {"status": "not_implemented", "app": app, "error": f"focus not implemented on {system}"}
    try:
        import json
        out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, timeout=5)
        clients = json.loads(out)
        matches = []
        for c in clients:
            cls = c.get("class", "").lower()
            title = c.get("title", "").lower()
            if app.lower() in cls or app.lower() in title:
                matches.append(c)
        if not matches:
            return {"status": "error", "app": app, "error": "No matching window found"}
        if len(matches) > 1:
            return {
                "status": "ambiguous",
                "app": app,
                "error": "Multiple matching windows; specify more precisely",
                "candidates": [{"class": m.get("class"), "title": m.get("title"), "address": m.get("address")} for m in matches],
            }
        addr = matches[0].get("address")
        subprocess.run(["hyprctl", "dispatch", f"focuswindow address:{addr}"], check=True, timeout=5)
        return {"status": "focused", "app": app, "address": addr}
    except subprocess.CalledProcessError as exc:
        return {"status": "error", "app": app, "error": f"hyprctl failed: {exc}"}
    except FileNotFoundError:
        return {"status": "error", "app": app, "error": "hyprctl not found (Hyprland not running?)"}
    except Exception as exc:
        return {"status": "error", "app": app, "error": str(exc)}


def close(app: str) -> dict[str, Any]:
    """Close a window matching the app name (substring match on class/title)."""
    system = platform.system()
    if system != "Linux":
        return {"status": "not_implemented", "app": app, "error": f"close not implemented on {system}"}
    try:
        import json
        out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, timeout=5)
        clients = json.loads(out)
        matches = []
        for c in clients:
            cls = c.get("class", "").lower()
            title = c.get("title", "").lower()
            if app.lower() in cls or app.lower() in title:
                matches.append(c)
        if not matches:
            return {"status": "error", "app": app, "error": "No matching window found"}
        if len(matches) > 1:
            return {
                "status": "ambiguous",
                "app": app,
                "error": "Multiple matching windows; specify more precisely",
                "candidates": [{"class": m.get("class"), "title": m.get("title"), "address": m.get("address")} for m in matches],
            }
        addr = matches[0].get("address")
        subprocess.run(["hyprctl", "dispatch", f"closewindow address:{addr}"], check=True, timeout=5)
        return {"status": "closed", "app": app, "address": addr}
    except subprocess.CalledProcessError as exc:
        return {"status": "error", "app": app, "error": f"hyprctl failed: {exc}"}
    except FileNotFoundError:
        return {"status": "error", "app": app, "error": "hyprctl not found (Hyprland not running?)"}
    except Exception as exc:
        return {"status": "error", "app": app, "error": str(exc)}
