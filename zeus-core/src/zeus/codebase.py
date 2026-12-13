"""Shared ZEUS workspace guard: repo confinement, denylist, and post-edit checks."""

from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path
from typing import Any

DENIED_DIR_NAMES = {
    ".venv",
    "node_modules",
    ".git",
    "__pycache__",
    "dist",
    "target",
}

DENIED_DIR_SEQUENCES: tuple[tuple[str, ...], ...] = (
    ("src-tauri", "gen"),
)

DENIED_FILE_PATTERNS = (
    ".env*",
    "*.db",
    "*.sqlite*",
    "*.pem",
    "*.key",
    "*secret*",
    "*credential*",
    ".ssh/*",
    ".gnupg/*",
    "id_rsa*",
)


def _derived_default_root() -> Path:
    return Path(__file__).resolve().parents[3]


def get_codebase_root() -> Path:
    """Return the configured codebase root, resolved."""
    try:
        from zeus.config import get_settings

        root = getattr(get_settings().codebase, "root", "") or ""
    except Exception:
        root = ""
    if not root:
        root = str(_derived_default_root())
    return Path(root).expanduser().resolve()


def _is_denied_name(name: str) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern) for pattern in DENIED_FILE_PATTERNS)


def is_denied_path(path: Path, root: Path) -> bool:
    """True if path (already relative to root, or at least its parts are inspectable) is denylisted."""
    try:
        rel_parts = path.relative_to(root).parts
    except ValueError:
        rel_parts = path.parts
    if any(part in DENIED_DIR_NAMES for part in rel_parts):
        return True
    for sequence in DENIED_DIR_SEQUENCES:
        for i in range(len(rel_parts) - len(sequence) + 1):
            if rel_parts[i : i + len(sequence)] == sequence:
                return True
    return _is_denied_name(path.name)


def resolve_in_root(path: str | Path, root: Path | str | None = None) -> Path:
    """Resolve ``path`` inside the codebase root, rejecting escapes and denylisted paths.

    Accepts repo-relative or absolute paths. Raises PermissionError on any violation.
    """
    resolved_root = Path(root).expanduser().resolve() if root is not None else get_codebase_root()
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = resolved_root / candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(resolved_root):
        raise PermissionError(
            f"Outside ZEUS workspace: {path} is outside {resolved_root}"
        )
    if is_denied_path(resolved, resolved_root):
        raise PermissionError(
            f"Outside ZEUS workspace: {path} is denylisted (secrets, databases, or ignored directories are never accessible)"
        )
    return resolved


def resolve_general_path(path: str | Path) -> Path:
    """Resolve a path for general filesystem access (not repo-confined).

    Expands ~, absolutizes relative paths against $HOME, resolves symlinks.
    Rejects paths matching the secret denylist (.env*, *.pem, *.key, *secret*,
    *credential*, .ssh/*, .gnupg/*, id_rsa*). Raises PermissionError on violation.
    """
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = Path.home() / candidate
    resolved = candidate.resolve()
    if is_denied_path(resolved, Path("/")):
        raise PermissionError(
            f"Access denied: {path} matches a secret/credential pattern"
        )
    return resolved


def run_checks(root: Path | str, rel_path: Path | str) -> dict[str, Any]:
    """Run the cheap deterministic check for an edited file.

    Synchronous (uses subprocess.run); call via asyncio.to_thread from async handlers.
    """
    resolved_root = Path(root).expanduser().resolve()
    suffix = Path(rel_path).suffix.lower()

    if suffix == ".py":
        command = [
            str(resolved_root / "zeus-core" / ".venv" / "bin" / "python"),
            "-m",
            "pytest",
            "-q",
            "tests",
        ]
        cwd = resolved_root / "zeus-core"
    elif suffix in {".ts", ".tsx", ".js", ".jsx"}:
        command = ["npm", "--prefix", str(resolved_root / "zeus-ui"), "exec", "tsc", "--noEmit"]
        cwd = resolved_root / "zeus-ui"
    else:
        return {"skipped": True, "reason": f"No check configured for '{suffix or '(no extension)'}'"}

    try:
        proc = subprocess.run(
            command,
            cwd=str(cwd),
            timeout=180,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        return {"command": command, "returncode": None, "error": str(exc), "output_tail": ""}
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="ignore")
        return {
            "command": command,
            "returncode": None,
            "error": "timeout after 180s",
            "output_tail": output[-1500:],
        }
    output = (proc.stdout or "") + (proc.stderr or "")
    return {"command": command, "returncode": proc.returncode, "output_tail": output[-1500:]}
