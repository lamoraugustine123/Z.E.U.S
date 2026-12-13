"""Keyboard/mouse simulation operations (Linux/Wayland with X11 fallback)."""

from __future__ import annotations

import platform
import shutil
import subprocess
from typing import Any


# Key name mapping for wtype
WTYPE_KEY_MAP = {
    "enter": "Return",
    "return": "Return",
    "tab": "Tab",
    "escape": "Escape",
    "esc": "Escape",
    "backspace": "BackSpace",
    "space": "space",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "home": "Home",
    "end": "End",
    "pageup": "Page_Up",
    "pagedown": "Page_Down",
    "insert": "Insert",
    "delete": "Delete",
    "f1": "F1",
    "f2": "F2",
    "f3": "F3",
    "f4": "F4",
    "f5": "F5",
    "f6": "F6",
    "f7": "F7",
    "f8": "F8",
    "f9": "F9",
    "f10": "F10",
    "f11": "F11",
    "f12": "F12",
}

# Modifier keys for wtype combo syntax
WTYPE_MODIFIERS = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "shift": "shift",
    "super": "super",
    "win": "super",
    "meta": "super",
}


def _normalize_key(key: str) -> str:
    """Normalize key name to wtype format."""
    return WTYPE_KEY_MAP.get(key.lower(), key)


def _parse_combo(key: str) -> tuple[list[str], str] | None:
    """Parse a key combo like 'ctrl+s' into (modifiers, key)."""
    parts = key.lower().split("+")
    if len(parts) < 2:
        return None
    modifiers = [WTYPE_MODIFIERS.get(p, p) for p in parts[:-1]]
    main_key = _normalize_key(parts[-1])
    return modifiers, main_key


def type_text(text: str) -> dict[str, Any]:
    """Type text via keyboard simulation."""
    system = platform.system()
    if system != "Linux":
        return {"status": "not_implemented", "error": f"type_text not implemented on {system}"}

    # Prefer wtype on Wayland
    if shutil.which("wtype"):
        try:
            subprocess.run(["wtype", "--", text], check=True, timeout=30)
            return {"status": "ok"}
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return {"status": "error", "error": str(exc)}

    # Fallback: xdotool
    if shutil.which("xdotool"):
        try:
            subprocess.run(["xdotool", "type", "--", text], check=True, timeout=30)
            return {"status": "ok"}
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return {"status": "error", "error": str(exc)}

    return {"status": "error", "error": "No input tool available (wtype or xdotool not found)"}


def press_key(key: str) -> dict[str, Any]:
    """Press a keyboard key (supports combos like 'ctrl+s')."""
    system = platform.system()
    if system != "Linux":
        return {"status": "not_implemented", "key": key, "error": f"press_key not implemented on {system}"}

    # Check for combo (e.g., ctrl+s, alt+F4)
    combo = _parse_combo(key)
    if combo:
        modifiers, main_key = combo

        # Try wtype first
        if shutil.which("wtype"):
            try:
                cmd = ["wtype"]
                for mod in modifiers:
                    cmd.extend(["-M", mod])
                cmd.extend(["-k", main_key])
                for mod in reversed(modifiers):
                    cmd.extend(["-m", mod])
                subprocess.run(cmd, check=True, timeout=10)
                return {"status": "ok", "key": key}
            except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
                return {"status": "error", "key": key, "error": str(exc)}

        # Fallback: xdotool
        if shutil.which("xdotool"):
            try:
                # xdotool uses '+' for combos
                xdotool_key = "+".join(modifiers + [main_key]).replace("ctrl", "Control").replace("alt", "Alt").replace("shift", "Shift").replace("super", "Super")
                subprocess.run(["xdotool", "key", xdotool_key], check=True, timeout=10)
                return {"status": "ok", "key": key}
            except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
                return {"status": "error", "key": key, "error": str(exc)}

        return {"status": "error", "key": key, "error": "No input tool available for combos"}

    # Single key
    normalized = _normalize_key(key)

    # Try wtype
    if shutil.which("wtype"):
        try:
            subprocess.run(["wtype", "-k", normalized], check=True, timeout=10)
            return {"status": "ok", "key": key}
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return {"status": "error", "key": key, "error": str(exc)}

    # Fallback: xdotool
    if shutil.which("xdotool"):
        try:
            xdotool_key = normalized.replace("Return", "Return").replace("BackSpace", "BackSpace").replace("Page_Up", "Page_Up").replace("Page_Down", "Page_Down")
            subprocess.run(["xdotool", "key", xdotool_key], check=True, timeout=10)
            return {"status": "ok", "key": key}
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return {"status": "error", "key": key, "error": str(exc)}

    return {"status": "error", "key": key, "error": "No input tool available (wtype or xdotool not found)"}


def click(x: int, y: int) -> dict[str, Any]:
    """Click at screen coordinates (best effort, requires xdotool or ydotool)."""
    system = platform.system()
    if system != "Linux":
        return {"status": "not_implemented", "x": x, "y": y, "error": f"click not implemented on {system}"}

    # Try xdotool (X11 only, may work on XWayland)
    if shutil.which("xdotool"):
        try:
            subprocess.run(["xdotool", "mousemove", str(x), str(y), "click", "1"], check=True, timeout=10)
            return {"status": "ok", "x": x, "y": y}
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return {"status": "error", "x": x, "y": y, "error": str(exc)}

    # Try ydotool (Wayland, requires daemon)
    if shutil.which("ydotool"):
        try:
            subprocess.run(["ydotool", "mousemove", str(x), str(y), "click", "1"], check=True, timeout=10)
            return {"status": "ok", "x": x, "y": y}
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return {"status": "error", "x": x, "y": y, "error": str(exc)}

    return {"status": "error", "x": x, "y": y, "error": "click unavailable: no ydotool/xdotool on this Wayland session"}
