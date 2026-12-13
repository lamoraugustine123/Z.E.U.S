"""Image generation REST API (spec §8–§10).

Style matches routes.py: query parameters, plain dict responses. The
Images-panel generate button is an explicit user action; image-to-image
uploads to non-local providers additionally require
``approve_external_upload=true``. Library files are served only from the
ZEUS images directory and are never public by default.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse

from zeus.imagegen.catalog import ProviderEntry
from zeus.imagegen.manager import get_image_manager
from zeus.utils.security import CAPABILITY_DESCRIPTIONS, get_permission_manager

router = APIRouter(prefix="/api/v1/images")
logger = logging.getLogger("zeus.api.images")


@router.get("", tags=["images"])
async def images_root() -> dict[str, Any]:
    return {"service": "zeus-imagegen", "endpoints": ["providers", "generate", "jobs", "library", "status"]}


@router.get("/status", tags=["images"])
async def image_status() -> dict[str, Any]:
    from zeus.config import get_settings

    manager = get_image_manager()
    settings = get_settings()
    providers = await manager.provider_statuses()
    return {
        "enabled": settings.image.enabled,
        "provider_priority": settings.image.provider_priority,
        "comfyui_url": settings.image.comfyui_url,
        "huggingface_configured": bool(settings.image.huggingface_token and settings.image.huggingface_model),
        "pollinations_key_configured": bool(settings.image.pollinations_api_key),
        "library_count": manager.library_total(),
        "providers": [
            {"id": p["id"], "available": p.get("available"), "message": p.get("status_message", "")}
            for p in providers
        ],
    }



@router.get("/providers", tags=["images"])
async def list_image_providers() -> list[dict[str, Any]]:
    return await get_image_manager().provider_statuses()


@router.post("/providers/manual", tags=["images"])
async def add_image_provider(
    name: str,
    website: str,
    kind: str = "website",
    automation_permitted: bool = False,
    free_tier: bool | None = None,
    free_api: bool | None = None,
    registration_required: bool | None = None,
    usage_limits: str = "",
    api_docs_url: str = "",
    limitations: str = "",
) -> dict[str, Any]:
    """Manually add a service/website to the catalogue (spec §4).

    Website entries are only automation-eligible when the user explicitly
    attests automation is permitted (automation_permitted=true)."""
    if kind not in ("api", "website", "local"):
        return {"error": f"Invalid kind '{kind}' (api|website|local)"}
    if not (website.startswith("https://") or website.startswith("http://")):
        return {"error": "website must be an http(s) URL"}
    manager = get_image_manager()
    slug = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-") or "provider"
    entry = ProviderEntry(
        id=slug,
        name=name,
        kind=kind,
        website=website,
        supports_text_to_image=True,
        free_tier=free_tier,
        free_api=free_api,
        free_website=True if kind == "website" else free_api,
        registration_required=registration_required,
        usage_limits=usage_limits,
        api_docs_url=api_docs_url,
        automation_permitted=automation_permitted if kind == "website" else None,
        auth_required=bool(registration_required),
        limitations=limitations or "User-added; capabilities unverified by ZEUS",
    )
    entry = manager.catalogue.add_or_update(entry)
    return entry.to_dict()


@router.delete("/providers/{provider_id}", tags=["images"])
async def delete_image_provider(provider_id: str) -> dict[str, Any]:
    manager = get_image_manager()
    if manager.catalogue.delete(provider_id):
        return {"status": "deleted", "provider": provider_id}
    return {"error": "Provider not found or is a built-in (built-ins cannot be deleted)"}


@router.post("/generate", tags=["images"])
async def generate_image(
    prompt: str,
    provider: str | None = None,
    width: int = 1024,
    height: int = 1024,
    count: int = 1,
    seed: int | None = None,
    source_image_id: str | None = None,
    site_id: str | None = None,
    approve_external_upload: bool = False,
) -> dict[str, Any]:
    manager = get_image_manager()
    if source_image_id:
        target = provider or "auto"
        # Image-to-image leaves the machine unless the chosen route is local
        # ComfyUI; external upload always needs the explicit approval flag.
        if target != "comfyui" and not approve_external_upload:
            return {
                "error": "Image-to-image sends your reference image to the provider; "
                "approve the upload in the Images panel (approve_external_upload=true) or use local ComfyUI",
                "needs_approval": True,
                "capability": "image.generate",
            }
    try:
        job = manager.create_job(
            prompt=prompt,
            provider=provider,
            width=width,
            height=height,
            count=count,
            seed=seed,
            source_image_id=source_image_id,
            site_id=site_id,
        )
    except Exception as exc:
        logger.warning("images.generate_failed error=%s", str(exc))
        return {"error": str(exc)}
    return {"job_id": job["id"], "status": job["status"]}


@router.get("/jobs", tags=["images"])
async def list_image_jobs(limit: int = 20) -> list[dict[str, Any]]:
    return get_image_manager().list_jobs(limit=limit)


@router.get("/jobs/{job_id}", tags=["images"])
async def get_image_job(job_id: str) -> dict[str, Any]:
    job = get_image_manager().get_job(job_id)
    if job is None:
        return {"error": "job not found"}
    # Surface a pending browser.run grant in job results to the UI as-is.
    return job


@router.post("/jobs/{job_id}/cancel", tags=["images"])
async def cancel_image_job(job_id: str) -> dict[str, Any]:
    job = await get_image_manager().cancel_job(job_id)
    if job is None:
        return {"error": "job not found"}
    return {"job_id": job_id, "status": job["status"]}


@router.get("/library", tags=["images"])
async def list_image_library(limit: int = 50, offset: int = 0, query: str | None = None) -> list[dict[str, Any]]:
    return get_image_manager().list_library(limit=limit, offset=offset, query=query)


@router.get("/library/{image_id}", tags=["images"])
async def get_image_library_item(image_id: str) -> dict[str, Any]:
    item = get_image_manager().get_library_image(image_id)
    if item is None:
        return {"error": "image not found"}
    return item


@router.get("/library/{image_id}/file", tags=["images"])
async def get_image_file(image_id: str):
    manager = get_image_manager()
    item = manager.get_library_image(image_id)
    if item is None:
        return {"error": "image not found"}
    path = Path(item["file_path"]).resolve()
    if manager.library_dir.resolve() not in path.parents:
        return {"error": "invalid image path"}
    if not path.exists():
        return {"error": "image file missing"}
    return FileResponse(path, media_type=f"image/{item['ext'] if item['ext'] != 'jpg' else 'jpeg'}")


@router.delete("/library/{image_id}", tags=["images"])
async def delete_image_library_item(image_id: str, confirm: bool = False) -> dict[str, Any]:
    if not confirm:
        return {"error": "Confirmation required: pass confirm=true to delete", "needs_confirmation": True}
    if get_image_manager().delete_library_image(image_id):
        return {"status": "deleted", "image_id": image_id}
    return {"error": "image not found"}


@router.get("/permissions-note", tags=["images"])
async def image_permission_note() -> dict[str, Any]:
    """Hint for the UI: browser-website generation also needs browser.run."""
    pm = get_permission_manager()
    return {
        "image.generate": {
            "granted": pm.check("image.generate"),
            "needs_prompt": pm.needs_prompt("image.generate"),
            "description": CAPABILITY_DESCRIPTIONS.get("image.generate", ""),
        },
        "browser.run": {
            "granted": pm.check("browser.run"),
            "needs_prompt": pm.needs_prompt("browser.run"),
            "description": CAPABILITY_DESCRIPTIONS.get("browser.run", ""),
        },
    }
