"""Shell command execution with timeout, streaming output, and guardrails."""

from __future__ import annotations

import re
import subprocess
from typing import Any


DESTRUCTIVE_PATTERNS = (
    re.compile(r"\brm\s+-rf\s+/\s*$", re.IGNORECASE),
    re.compile(r"\brm\s+-rf\s+~/", re.IGNORECASE),
    re.compile(r"\brm\s+-rf\s+\$\{HOME\}", re.IGNORECASE),
    re.compile(r"\brm\s+-rf\s+\$HOME", re.IGNORECASE),
    re.compile(r"\bmkfs\b", re.IGNORECASE),
    re.compile(r"\bdd\s+.*\bof=/dev/", re.IGNORECASE),
    re.compile(r"\b(shutdown|reboot|poweroff|halt)\b", re.IGNORECASE),
    re.compile(r":\s*\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", re.IGNORECASE),  # fork bomb
)


def _is_destructive(command: str) -> bool:
    """Check if command matches any destructive pattern."""
    return any(pattern.search(command) for pattern in DESTRUCTIVE_PATTERNS)


def _cap_output(text: str, max_chars: int = 8000) -> str:
    """Cap output to max_chars, keeping the tail."""
    if len(text) <= max_chars:
        return text
    marker = "...[truncated]..."
    keep = max_chars - len(marker)
    return marker + text[-keep:]


def run(command: str, timeout: float = 30.0) -> dict[str, Any]:
    if _is_destructive(command):
        return {
            "status": "error",
            "error": "Command refused by destructive-command guardrail",
            "refused": True,
        }
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return {
            "status": "success" if result.returncode == 0 else "error",
            "returncode": result.returncode,
            "stdout": _cap_output(result.stdout),
            "stderr": _cap_output(result.stderr),
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "status": "timeout",
            "stdout": _cap_output(exc.stdout.decode() if exc.stdout else ""),
            "stderr": _cap_output(exc.stderr.decode() if exc.stderr else ""),
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}
