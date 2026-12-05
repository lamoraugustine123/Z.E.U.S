"""Shell command execution with timeout and streaming output."""

from __future__ import annotations

import subprocess
from typing import Any


def run(command: str, timeout: float = 30.0) -> dict[str, Any]:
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
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "status": "timeout",
            "stdout": exc.stdout.decode() if exc.stdout else "",
            "stderr": exc.stderr.decode() if exc.stderr else "",
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}
