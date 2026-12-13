"""Image generation plugin: exposes ZEUS Image Library tools to the LLM.

image.generate runs a full manager job synchronously (the chat tool loop
awaits it) and returns library metadata. It is gated by the
``image.generate`` capability, so the first use pops the permission prompt
and granting retries automatically. Library deletion is gated by
``filesystem.delete``.
"""

from __future__ import annotations

import logging
from typing import Any

from zeus.plugins.base import Tool, ZeusPlugin

logger = logging.getLogger("zeus.plugins.image_generation")


class ImageGenerationPlugin(ZeusPlugin):
    name = "image_generation"
    version = "0.1.0"
    description = "Hybrid free/local image generation into the ZEUS Image Library"
    capabilities: list[str] = ["image.generate"]

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="image.generate",
                description=(
                    "Generate image(s) from a text prompt using ZEUS's verified free providers "
                    "(Pollinations free API first, then any automation-permitted website you added, "
                    "or local ComfyUI when running). Results are saved to the ZEUS Image Library; "
                    "returns image ids, provider and dimensions. Use aspect-appropriate sizes "
                    "(square 1024x1024, wide 1280x720, tall 720x1280). For image-to-image, pass "
                    "source_image_id of a library image (local ComfyUI only — external upload needs "
                    "explicit user approval, so prefer asking the user to use the Images panel)."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "prompt": {"type": "string", "description": "What to draw"},
                        "width": {"type": "integer", "description": "Image width in px (default 1024)", "default": 1024},
                        "height": {"type": "integer", "description": "Image height in px (default 1024)", "default": 1024},
                        "count": {"type": "integer", "description": "Variations to generate (1-4, default 1)", "default": 1},
                        "seed": {"type": "integer", "description": "Optional seed; variations increment it"},
                        "provider": {
                            "type": "string",
                            "description": "pollinations | huggingface | browser | comfyui (omit = auto with fallback)",
                        },
                        "source_image_id": {"type": "string", "description": "Library image id to edit (image-to-image, ComfyUI)"},
                    },
                    "required": ["prompt"],
                    "additionalProperties": False,
                },
                capability="image.generate",
                handler=self._generate,
            ),
            Tool(
                name="image.library_list",
                description="List images in the ZEUS Image Library (newest first). Read-only.",
                parameters={
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer", "description": "Max images to return (default 20)", "default": 20},
                        "query": {"type": "string", "description": "Optional prompt substring filter"},
                    },
                    "additionalProperties": False,
                },
                handler=self._list,
            ),
            Tool(
                name="image.library_delete",
                description="Delete one image from the ZEUS Image Library by id. Requires confirm=true.",
                parameters={
                    "type": "object",
                    "properties": {
                        "image_id": {"type": "string", "description": "Library image id to delete"},
                        "confirm": {"type": "boolean", "description": "Must be true to actually delete"},
                    },
                    "required": ["image_id"],
                    "additionalProperties": False,
                },
                capability="filesystem.delete",
                handler=self._delete,
            ),
        ]

    async def _generate(
        self,
        prompt: str,
        width: int = 1024,
        height: int = 1024,
        count: int = 1,
        seed: int | None = None,
        provider: str | None = None,
        source_image_id: str | None = None,
    ) -> dict[str, Any]:
        from zeus.imagegen.manager import get_image_manager

        try:
            width, height, count = int(width), int(height), int(count)
        except (TypeError, ValueError):
            width, height, count = 1024, 1024, 1
        manager = get_image_manager()
        try:
            job = manager.create_job(
                prompt=str(prompt),
                provider=provider,
                width=width,
                height=height,
                count=count,
                seed=seed,
                source_image_id=source_image_id,
            )
        except Exception as exc:
            logger.error("image.generate.create_failed error=%s", str(exc))
            return {"error": str(exc)}
        # Tool calls are awaited by the chat loop; ComfyUI on CPU can be slow,
        # so wait generously (the job keeps running in the backend regardless).
        finished = await manager.wait_job(job["id"], timeout=1800)
        if finished is None:
            finished = manager.get_job(job["id"]) or job
        results = finished.get("results") if isinstance(finished.get("results"), dict) else {}
        if results.get("needs_prompt"):
            return {
                "error": f"Permission required: {results.get('capability')}",
                "needs_prompt": True,
                "capability": results.get("capability"),
                "description": results.get("description", ""),
                "high_risk": bool(results.get("high_risk", False)),
                "previously_denied": bool(results.get("previously_denied", False)),
            }
        images = results.get("images") or []
        if finished.get("status") == "completed" and images:
            return {
                "status": "ok",
                "job_id": job["id"],
                "provider": finished.get("provider"),
                "fallback_from": results.get("fallback_from"),
                "images": [
                    {
                        "id": img.get("id"),
                        "prompt": img.get("prompt"),
                        "provider": img.get("provider"),
                        "model": img.get("model"),
                        "width": img.get("width"),
                        "height": img.get("height"),
                        "seed": img.get("seed"),
                    }
                    for img in images
                ],
                "note": "Saved to the ZEUS Image Library (Images panel). Mention the image id(s) to the user.",
            }
        return {
            "error": finished.get("error") or "Image generation failed",
            "job_id": job["id"],
            "status": finished.get("status"),
            "attempts": results.get("attempts", []),
        }

    async def _list(self, limit: int = 20, query: str | None = None) -> dict[str, Any]:
        from zeus.imagegen.manager import get_image_manager

        try:
            limit = int(limit)
        except (TypeError, ValueError):
            limit = 20
        items = get_image_manager().list_library(limit=limit, query=query)
        return {
            "images": [
                {
                    "id": i.get("id"),
                    "prompt": i.get("prompt"),
                    "provider": i.get("provider"),
                    "model": i.get("model"),
                    "width": i.get("width"),
                    "height": i.get("height"),
                    "created_at": i.get("created_at"),
                    "source_image_id": i.get("source_image_id"),
                }
                for i in items
            ]
        }

    async def _delete(self, image_id: str, confirm: bool = False) -> dict[str, Any]:
        if confirm is not True:
            return {"error": "Refusing to delete without confirm=true", "image_id": image_id}
        from zeus.imagegen.manager import get_image_manager

        if get_image_manager().delete_library_image(str(image_id)):
            return {"status": "deleted", "image_id": image_id}
        return {"error": "Image not found in library", "image_id": image_id}
