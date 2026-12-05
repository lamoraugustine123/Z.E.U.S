"""File system automation operations."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


def read_text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def write_text(path: str, content: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def list_dir(path: str, recursive: bool = False) -> list[dict[str, Any]]:
    p = Path(path)
    results = []
    iterator = p.rglob("*") if recursive else p.iterdir()
    for entry in iterator:
        results.append(
            {
                "name": entry.name,
                "path": str(entry),
                "is_dir": entry.is_dir(),
                "is_file": entry.is_file(),
                "size": entry.stat().st_size if entry.is_file() else None,
            }
        )
    return results


def exists(path: str) -> bool:
    return Path(path).exists()


def delete(path: str) -> None:
    p = Path(path)
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink()


def copy(src: str, dst: str) -> None:
    s, d = Path(src), Path(dst)
    if s.is_dir():
        shutil.copytree(s, d, dirs_exist_ok=True)
    else:
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(s, d)
