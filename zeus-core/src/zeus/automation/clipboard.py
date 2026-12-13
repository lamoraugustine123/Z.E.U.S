"""Clipboard read/write operations (Linux/Wayland with X11 fallback)."""

from __future__ import annotations

import platform
import shutil
import subprocess
from typing import Any


def _get_clipboard_tools() -> tuple[str | None, str | None]:
    """Return (copy_tool, paste_tool) for the current platform."""
    system = platform.system()
    if system != "Linux":
        return None, None

    # Wayland: prefer wl-copy/wl-paste
    if shutil.which("wl-copy") and shutil.which("wl-paste"):
        return "wl-copy", "wl-paste"

    # X11 fallback: xclip
    if shutil.which("xclip"):
        return "xclip", "xclip"

    return None, None


def read() -> str:
    """Read clipboard contents."""
    system = platform.system()
    if system != "Linux":
        return ""

    copy_tool, paste_tool = _get_clipboard_tools()
    if paste_tool == "wl-paste":
        try:
            return subprocess.check_output(["wl-paste", "--no-newline"], text=True, timeout=5)
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
            return ""
    elif paste_tool == "xclip":
        try:
            return subprocess.check_output(["xclip", "-o", "-selection", "clipboard"], text=True, timeout=5)
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
            return ""
    return ""


def write(text: str) -> None:
    """Write text to clipboard."""
    system = platform.system()
    if system != "Linux":
        return

    copy_tool, _ = _get_clipboard_tools()
    if copy_tool == "wl-copy":
        try:
            subprocess.run(["wl-copy"], input=text, text=True, check=True, timeout=5)
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
            pass
    elif copy_tool == "xclip":
        try:
            subprocess.run(["xclip", "-selection", "clipboard"], input=text, text=True, check=True, timeout=5)
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
            pass


def history() -> list[dict[str, Any]]:
    """Get clipboard history (not implemented, returns empty list)."""
    return []
