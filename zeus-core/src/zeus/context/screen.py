"""Screen capture module using mss (cross-platform)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def capture_screen(monitor: int = 0, output_path: str | None = None) -> dict[str, Any]:
    """Capture the screen (or a specific monitor).

    Args:
        monitor: Monitor index (0 = all monitors combined, 1+ = specific monitor).
        output_path: Optional path to save the captured PNG.

    Returns:
        Dict with width, height, format, and optional saved path. On failure,
        returns an 'error' key.
    """
    try:
        import mss  # type: ignore
    except ImportError:
        return {"error": "mss is not installed. Run: pip install mss"}

    try:
        with mss.mss() as sct:
            if monitor == 0:
                # mss monitor 0 is the full screen across all monitors
                shot = sct.grab(sct.monitors[0])
            else:
                if monitor >= len(sct.monitors):
                    return {
                        "error": f"Monitor {monitor} not found (available: 0-{len(sct.monitors) - 1})"
                    }
                shot = sct.grab(sct.monitors[monitor])

            result: dict[str, Any] = {
                "width": shot.width,
                "height": shot.height,
                "format": "RGB",
                "monitor": monitor,
            }

            if output_path:
                p = Path(output_path)
                p.parent.mkdir(parents=True, exist_ok=True)
                mss.tools.to_png(shot.rgb, shot.size, output=str(p))
                result["saved_path"] = str(p)

            return result
    except Exception as exc:
        return {"error": str(exc)}


def list_monitors() -> list[dict[str, Any]]:
    """List available monitors."""
    try:
        import mss  # type: ignore
    except ImportError:
        return [{"error": "mss is not installed"}]

    with mss.mss() as sct:
        monitors = []
        for i, mon in enumerate(sct.monitors):
            monitors.append(
                {
                    "index": i,
                    "left": mon["left"],
                    "top": mon["top"],
                    "width": mon["width"],
                    "height": mon["height"],
                    "is_primary": i == 0,
                }
            )
        return monitors
