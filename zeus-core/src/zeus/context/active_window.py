"""Active window detection module (cross-platform)."""

from __future__ import annotations

import platform
import subprocess
from typing import Any


def get_active_window() -> dict[str, Any] | None:
    """Get information about the currently active window.

    Returns a dict with title, app, pid, and platform-specific fields,
    or None if no active window could be detected.
    """
    system = platform.system()
    try:
        if system == "Darwin":
            return _get_active_window_macos()
        if system == "Windows":
            return _get_active_window_windows()
        return _get_active_window_linux()
    except Exception:
        return None


def _get_active_window_linux() -> dict[str, Any] | None:
    # Try xdotool first
    try:
        out = subprocess.check_output(
            ["xdotool", "getactivewindow", "getwindowname"], text=True, timeout=5
        ).strip()
        pid_out = subprocess.check_output(
            ["xdotool", "getactivewindow", "getwindowpid"], text=True, timeout=5
        ).strip()
        return {
            "title": out,
            "app": out,
            "pid": int(pid_out) if pid_out.isdigit() else None,
            "platform": "linux",
        }
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Fallback: wmctrl
    try:
        out = subprocess.check_output(
            ["wmctrl", "-d"], text=True, timeout=5
        )
        active_line = [l for l in out.splitlines() if "*" in l.split()[:2]]
        if active_line:
            parts = active_line[0].split(None, 3)
            if len(parts) >= 4:
                return {
                    "title": parts[3],
                    "app": parts[3],
                    "pid": None,
                    "platform": "linux",
                }
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        pass

    return None


def _get_active_window_macos() -> dict[str, Any] | None:
    try:
        script = (
            'tell application "System Events" to get '
            '{name, process id, frontmost} of (first process whose frontmost is true}'
        )
        out = subprocess.check_output(
            ["osascript", "-e", script], text=True, timeout=5
        ).strip()
        # osascript returns: "AppName, pid, true"
        parts = out.split(",", 2)
        if len(parts) >= 2:
            return {
                "title": parts[0].strip(),
                "app": parts[0].strip(),
                "pid": int(parts[1].strip()) if parts[1].strip().isdigit() else None,
                "platform": "darwin",
            }
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return None


def _get_active_window_windows() -> dict[str, Any] | None:
    try:
        import win32gui  # type: ignore

        hwnd = win32gui.GetForegroundWindow()
        title = win32gui.GetWindowText(hwnd)
        _, pid = win32gui.GetWindowThreadProcessId(hwnd)
        return {"title": title, "app": title, "pid": pid, "platform": "windows"}
    except ImportError:
        pass
    except Exception:
        pass
    return None


def list_windows() -> list[dict[str, Any]]:
    """List all visible windows (best effort, Linux via wmctrl)."""
    try:
        out = subprocess.check_output(["wmctrl", "-l"], text=True, timeout=5)
        windows = []
        for line in out.strip().splitlines():
            parts = line.split(None, 3)
            if len(parts) >= 4:
                windows.append(
                    {
                        "wid": parts[0],
                        "desktop": parts[1],
                        "pid": parts[2],
                        "title": parts[3],
                    }
                )
        return windows
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return []
