"""Document generation and conversion plugin (hybrid: LibreOffice + openpyxl/python-pptx)."""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from zeus.codebase import resolve_general_path
from zeus.plugins.base import Tool, ZeusPlugin

logger = logging.getLogger("zeus.plugins.documents")


class DocumentsPlugin(ZeusPlugin):
    name = "documents"
    version = "0.1.0"
    description = "Document conversion and creation (LibreOffice headless, openpyxl, python-pptx)"
    capabilities: list[str] = ["filesystem.write"]

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="docs.convert",
                description=(
                    "Convert a document to another format using LibreOffice headless. "
                    "Supports: docx, odt, pdf, xlsx, csv, pptx, txt. "
                    "For formatted docx/odt, prefer HTML source (LibreOffice imports .md poorly). "
                    "Uses a separate UserInstallation profile to avoid conflicts with running LibreOffice GUI."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Source file path"},
                        "format": {"type": "string", "description": "Target format (docx, odt, pdf, xlsx, csv, pptx, txt)"},
                        "out_path": {"type": "string", "description": "Output file path (optional, defaults to same dir with new extension)"},
                    },
                    "required": ["path", "format"],
                    "additionalProperties": False,
                },
                capability="filesystem.write",
                handler=self._convert,
            ),
            Tool(
                name="docs.create_spreadsheet",
                description=(
                    "Create a spreadsheet (.xlsx) with specified sheets and data. "
                    "Each sheet: {name: string, rows: [[cell, ...], ...]}. "
                    "Parent directories are created automatically."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Output .xlsx file path"},
                        "sheets": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string", "description": "Sheet name"},
                                    "rows": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
                                },
                                "required": ["name", "rows"],
                                "additionalProperties": False,
                            },
                        },
                    },
                    "required": ["path", "sheets"],
                    "additionalProperties": False,
                },
                capability="filesystem.write",
                handler=self._create_spreadsheet,
            ),
            Tool(
                name="docs.create_presentation",
                description=(
                    "Create a presentation (.pptx) with title slide and bullet slides. "
                    "Each slide: {title: string, bullets: [string, ...]}. "
                    "Parent directories are created automatically."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Output .pptx file path"},
                        "slides": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "title": {"type": "string", "description": "Slide title"},
                                    "bullets": {"type": "array", "items": {"type": "string"}},
                                },
                                "required": ["title", "bullets"],
                                "additionalProperties": False,
                            },
                        },
                    },
                    "required": ["path", "slides"],
                    "additionalProperties": False,
                },
                capability="filesystem.write",
                handler=self._create_presentation,
            ),
        ]

    async def _convert(self, path: str, format: str, out_path: str | None = None) -> dict[str, Any]:
        # Validate format
        valid_formats = {"docx", "odt", "pdf", "xlsx", "csv", "pptx", "txt"}
        if format not in valid_formats:
            return {"error": f"Unsupported format: {format}. Valid: {', '.join(sorted(valid_formats))}"}

        try:
            src = resolve_general_path(path)
        except PermissionError as exc:
            return {"error": str(exc)}

        if not src.exists():
            return {"error": f"Source file not found: {path}"}

        # Determine output path
        if out_path:
            try:
                dst = resolve_general_path(out_path)
            except PermissionError as exc:
                return {"error": str(exc)}
        else:
            # Default: same directory, new extension
            format_ext = {"docx": ".docx", "odt": ".odt", "pdf": ".pdf", "xlsx": ".xlsx", "csv": ".csv", "pptx": ".pptx", "txt": ".txt"}
            dst = src.with_suffix(format_ext.get(format, f".{format}"))

        # Ensure output directory exists
        dst.parent.mkdir(parents=True, exist_ok=True)

        # Create a temporary LibreOffice profile to avoid conflicts with running GUI instance
        with tempfile.TemporaryDirectory(prefix="zeus-lo-profile-") as profile_dir:
            # LibreOffice conversion command
            cmd = [
                "soffice",
                "--headless",
                f"-env:UserInstallation=file://{profile_dir}",
                "--convert-to",
                format,
                "--outdir",
                str(dst.parent),
                str(src),
            ]

            try:
                # Run with timeout (120s for large documents)
                proc = await asyncio.to_thread(
                    subprocess.run,
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            except subprocess.TimeoutExpired:
                return {"error": "LibreOffice conversion timed out after 120s"}
            except FileNotFoundError:
                return {"error": "LibreOffice (soffice) not found in PATH"}
            except Exception as exc:
                return {"error": str(exc)}

        # Check if conversion succeeded by looking for output file
        if not dst.exists():
            # LibreOffice sometimes uses a different output name
            # Look for any file with the target extension in the output dir
            candidates = list(dst.parent.glob(f"*{dst.suffix}"))
            if candidates:
                dst = candidates[0]
            else:
                return {
                    "error": "Conversion failed: output file not created",
                    "stdout_tail": proc.stdout[-2000:] if proc.stdout else "",
                    "stderr_tail": proc.stderr[-2000:] if proc.stderr else "",
                }

        return {
            "status": "ok",
            "output_path": str(dst),
            "format": format,
            "stdout_tail": proc.stdout[-2000:] if proc.stdout else "",
            "stderr_tail": proc.stderr[-2000:] if proc.stderr else "",
        }

    async def _create_spreadsheet(self, path: str, sheets: list[dict[str, Any]]) -> dict[str, Any]:
        # Check if openpyxl is available
        try:
            import openpyxl
        except ImportError:
            return {"error": "openpyxl not installed. Run: pip install openpyxl"}

        try:
            dst = resolve_general_path(path)
        except PermissionError as exc:
            return {"error": str(exc)}

        if not str(dst).endswith(".xlsx"):
            return {"error": "Output path must have .xlsx extension"}

        dst.parent.mkdir(parents=True, exist_ok=True)

        wb = openpyxl.Workbook()
        sheet_names = []

        for i, sheet_data in enumerate(sheets):
            name = sheet_data.get("name", f"Sheet{i+1}")
            rows = sheet_data.get("rows", [])

            if i == 0:
                ws = wb.active
                ws.title = name
            else:
                ws = wb.create_sheet(title=name)

            for row_idx, row in enumerate(rows, 1):
                for col_idx, cell_value in enumerate(row, 1):
                    ws.cell(row=row_idx, column=col_idx, value=cell_value)

            sheet_names.append(name)

        try:
            wb.save(str(dst))
        except Exception as exc:
            return {"error": f"Failed to save spreadsheet: {exc}"}

        return {"status": "ok", "path": str(dst), "sheets": sheet_names}

    async def _create_presentation(self, path: str, slides: list[dict[str, Any]]) -> dict[str, Any]:
        # Check if python-pptx is available
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
        except ImportError:
            return {"error": "python-pptx not installed. Run: pip install python-pptx"}

        try:
            dst = resolve_general_path(path)
        except PermissionError as exc:
            return {"error": str(exc)}

        if not str(dst).endswith(".pptx"):
            return {"error": "Output path must have .pptx extension"}

        dst.parent.mkdir(parents=True, exist_ok=True)

        prs = Presentation()
        slide_count = 0

        for slide_data in slides:
            title = slide_data.get("title", "")
            bullets = slide_data.get("bullets", [])

            # Use title slide layout for first slide, blank for others
            if slide_count == 0:
                slide_layout = prs.slide_layouts[0]  # Title slide
            else:
                slide_layout = prs.slide_layouts[6]  # Blank layout

            slide = prs.slides.add_slide(slide_layout)
            slide_count += 1

            if slide_count == 1:
                # Title slide
                if slide.shapes.title:
                    slide.shapes.title.text = title
                # Subtitle placeholder
                for shape in slide.placeholders:
                    if shape.placeholder_format.idx == 1:  # Subtitle
                        shape.text = "\n".join(bullets)
                        break
            else:
                # Content slide with title and bullets
                # Add title textbox
                txBox = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.8))
                tf = txBox.text_frame
                tf.text = title
                for paragraph in tf.paragraphs:
                    paragraph.font.size = Pt(32)
                    paragraph.font.bold = True

                # Add bullets textbox
                if bullets:
                    bullet_text = "\n".join(f"• {b}" for b in bullets)
                    txBox2 = slide.shapes.add_textbox(Inches(0.5), Inches(1.5), Inches(9), Inches(5))
                    tf2 = txBox2.text_frame
                    tf2.word_wrap = True
                    tf2.text = bullet_text
                    for paragraph in tf2.paragraphs:
                        paragraph.font.size = Pt(18)
                        paragraph.space_after = Pt(6)

        try:
            prs.save(str(dst))
        except Exception as exc:
            return {"error": f"Failed to save presentation: {exc}"}

        return {"status": "ok", "path": str(dst), "slides": slide_count}