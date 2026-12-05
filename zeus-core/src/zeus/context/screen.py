"""Screen capture and OCR context provider."""

from __future__ import annotations

from typing import Any


def capture_screen() -> dict[str, Any]:
    return {"status": "not_implemented"}


def ocr_text(image_path: str) -> str:
    return ""
