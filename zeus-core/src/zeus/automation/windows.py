"""Window management operations (Hyprland/Wayland, with xdotool/wmctrl fallback)."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
from typing import Any


def list_windows() -> list[dict[str, Any]]:
    system = platform.system()
    if system != "Linux":
        return []

    # Try Hyprland first
    try:
        out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, timeout=5)
        clients = json.loads(out)
        windows = []
        for c in clients:
            windows.append(
                {
                    "address": c.get("address"),
                    "class": c.get("class"),
                    "title": c.get("title"),
                    "pid": c.get("pid"),
                    "workspace": c.get("workspace", {}).get("id") if c.get("workspace") else None,
                    "mapped": c.get("mapped", True),
                }
            )
        return windows
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError):
        pass

    # Fallback: xdotool
    if shutil.which("xdotool"):
        try:
            out = subprocess.check_output(["xdotool", "search", "--onlyvisible", "--name", "."], text=True, timeout=5)
            windows = []
            for wid in out.strip().splitlines():
                if wid.strip():
                    try:
                        name = subprocess.check_output(["xdotool", "getwindowname", wid], text=True, timeout=2).strip()
                        pid_out = subprocess.check_output(["xdotool", "getwindowpid", wid], text=True, timeout=2).strip()
                        windows.append(
                            {
                                "address": wid,
                                "class": name,
                                "title": name,
                                "pid": int(pid_out) if pid_out.isdigit() else None,
                                "workspace": None,
                                "mapped": True,
                            }
                        )
                    except Exception:
                        continue
            return windows
        except Exception:
            pass

    # Fallback: wmctrl
    if shutil.which("wmctrl"):
        try:
            out = subprocess.check_output(["wmctrl", "-l"], text=True, timeout=5)
            windows = []
            for line in out.strip().splitlines():
                parts = line.split(None, 3)
                if len(parts) >= 4:
                    windows.append(
                        {
                            "address": parts[0],
                            "class": parts[3],
                            "title": parts[3],
                            "pid": int(parts[2]) if parts[2].isdigit() else None,
                            "workspace": int(parts[1]) if parts[1].isdigit() else None,
                            "mapped": True,
                        }
                    )
            return windows
        except Exception:
            pass

    return []


def focus_window(title: str) -> dict[str, Any]:
    """Focus a window by title/class substring match (Hyprland first, then fallbacks)."""
    system = platform.system()
    if system != "Linux":
        return {"status": "not_implemented", "title": title, "error": f"focus_window not implemented on {system}"}

    # Try Hyprland first
    if shutil.which("hyprctl"):
        try:
            out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, timeout=5)
            clients = json.loads(out)
            matches = []
            for c in clients:
                cls = (c.get("class") or "").lower()
                win_title = (c.get("title") or "").lower()
                if title.lower() in cls or title.lower() in win_title:
                    matches.append(c)
            if not matches:
                return {"status": "error", "title": title, "error": "No matching window found"}
            if len(matches) > 1:
                return {
                    "status": "ambiguous",
                    "title": title,
                    "error": "Multiple matching windows; specify more precisely",
                    "candidates": [{"class": m.get("class"), "title": m.get("title"), "address": m.get("address")} for m in matches],
                }
            addr = matches[0].get("address")
            subprocess.run(["hyprctl", "dispatch", f"focuswindow address:{addr}"], check=True, timeout=5)
            return {"status": "focused", "title": title, "address": addr}
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError):
            pass

    # Fallback: xdotool
    if shutil.which("xdotool"):
        try:
            out = subprocess.check_output(["xdotool", "search", "--onlyvisible", "--name", title], text=True, timeout=5)
            wids = out.strip().splitlines()
            if not wids:
                return {"status": "error", "title": title, "error": "No matching window found"}
            if len(wids) > 1:
                return {
                    "status": "ambiguous",
                    "title": title,
                    "error": "Multiple matching windows",
                    "candidates": [{"wid": w} for w in wids],
                }
            subprocess.run(["xdotool", "windowactivate", wids[0]], check=True, timeout=5)
            return {"status": "focused", "title": title, "address": wids[0]}
        except Exception:
            pass

    # Fallback: wmctrl
    if shutil.which("wmctrl"):
        try:
            out = subprocess.check_output(["wmctrl", "-l"], text=True, timeout=5)
            matches = []
            for line in out.strip().splitlines():
                parts = line.split(None, 3)
                if len(parts) >= 4 and title.lower() in parts[3].lower():
                    matches.append(parts)
            if not matches:
                return {"status": "error", "title": title, "error": "No matching window found"}
            if len(matches) > 1:
                return {
                    "status": "ambiguous",
                    "title": title,
                    "error": "Multiple matching windows",
                    "candidates": [{"wid": m[0], "title": m[3]} for m in matches],
                }
            subprocess.run(["wmctrl", "-i", "-a", matches[0][0]], check=True, timeout=5)
            return {"status": "focused", "title": title, "address": matches[0][0]}
        except Exception:
            pass

    return {"status": "error", "title": title, "error": "No window-management tool available (hyprctl, xdotool, wmctrl not found)"}


def get_active_window() -> dict[str, Any] | None:
    """Get the currently active window (Hyprland first, then fallbacks)."""
    system = platform.system()
    if system != "Linux":
        return None

    # Try Hyprland first
    if shutil.which("hyprctl"):
        try:
            out = subprocess.check_output(["hyprctl", "activewindow", "-j"], text=True, timeout=5)
            c = json.loads(out)
            if c:
                return {
                    "address": c.get("address"),
                    "class": c.get("class"),
                    "title": c.get("title"),
                    "pid": c.get("pid"),
                    "workspace": c.get("workspace", {}).get("id") if c.get("workspace") else None,
                    "platform": "linux",
                }
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError):
            pass

    # Fallback: xdotool
    if shutil.which("xdotool"):
        try:
            out = subprocess.check_output(["xdotool", "getactivewindow", "getwindowname"], text=True, timeout=5).strip()
            pid_out = subprocess.check_output(["xdotool", "getactivewindow", "getwindowpid"], text=True, timeout=5).strip()
            return {
                "title": out,
                "class": out,
                "pid": int(pid_out) if pid_out.isdigit() else None,
                "platform": "linux",
            }
        except Exception:
            pass

    # Fallback: wmctrl
    if shutil.which("wmctrl"):
        try:
            out = subprocess.check_output(["wmctrl", "-d"], text=True, timeout=5)
            active_line = [l for l in out.splitlines() if "*" in l.split()[:2]]
            if active_line:
                parts = active_line[0].split(None, 3)
                if len(parts) >= 4:
                    return {
                        "title": parts[3],
                        "class": parts[3],
                        "pid": None,
                        "platform": "linux",
                    }
        except Exception:
            pass

    return None
