"""ImageGenerationManager: provider selection/fallback, jobs, quota, library.

Pipeline (spec §3/§8): request → evaluate providers (availability, verified
free access, quota, capability support) → generate with fallback on failure
(never duplicating a possibly-still-running job) → validate → save to the
ZEUS Image Library → return metadata to the caller.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from zeus.imagegen.catalog import ProviderCatalogue
from zeus.imagegen.providers import (
    BaseProvider,
    GeneratedImage,
    ImageRequest,
    NeedsPromptError,
    ProviderCancelled,
    ProviderError,
    ProviderTimeout,
    build_providers,
)

TERMINAL_STATUSES = ("completed", "failed", "cancelled")


def _parse_json(raw: Any, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


class ImageGenerationManager:
    def __init__(self, db: Any, providers: dict[str, BaseProvider], catalogue: ProviderCatalogue, settings: Any):
        self._db = db
        self._providers = providers
        self._catalogue = catalogue
        self._settings = settings
        self._tasks: dict[str, asyncio.Task] = {}
        self._cancel_events: dict[str, asyncio.Event] = {}
        self._source_paths: dict[str, str | None] = {}
        self._active_provider: BaseProvider | None = None
        self.sweep_interrupted()

    # -- library storage -------------------------------------------------

    @property
    def catalogue(self) -> ProviderCatalogue:
        return self._catalogue

    def library_total(self) -> int:
        row = self._db.fetchone("SELECT COUNT(*) AS n FROM image_library")
        return int(row["n"]) if row else 0

    @property
    def library_dir(self) -> Path:
        path = Path(self._db.path).expanduser().parent / "images"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def sweep_interrupted(self) -> None:
        try:
            self._db.execute(
                "UPDATE image_jobs SET status='failed', error='Interrupted by ZEUS restart', updated_at=datetime('now') "
                "WHERE status IN ('queued','running')"
            )
        except Exception:
            pass

    # -- jobs ------------------------------------------------------------

    def create_job(
        self,
        *,
        prompt: str,
        enhanced_prompt: str | None = None,
        provider: str | None = None,
        width: int = 1024,
        height: int = 1024,
        count: int = 1,
        seed: int | None = None,
        source_image_id: str | None = None,
        source_path: str | None = None,
        site_id: str | None = None,
        denoise: float = 0.75,
    ) -> dict[str, Any]:
        if not self._settings.image.enabled:
            raise ProviderError("Image generation is disabled in ZEUS settings (zeus_image_enabled)")
        count = max(1, min(int(count), int(self._settings.image.max_images_per_job)))
        job_id = uuid.uuid4().hex
        settings_payload = {
            "provider": provider,
            "width": width,
            "height": height,
            "count": count,
            "seed": seed,
            "site_id": site_id,
            "denoise": denoise,
        }
        self._db.execute(
            "INSERT INTO image_jobs (id, prompt, enhanced_prompt, provider, status, width, height, count, seed, "
            "source_image_id, settings_json) VALUES (?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?)",
            (job_id, prompt, enhanced_prompt, provider, width, height, count, seed, source_image_id, json.dumps(settings_payload)),
        )
        self._source_paths[job_id] = source_path
        task = asyncio.get_running_loop().create_task(self._run_job(job_id))
        self._tasks[job_id] = task
        return self.get_job(job_id) or {"id": job_id, "status": "queued", "prompt": prompt}

    async def wait_job(self, job_id: str, timeout: float | None = None) -> dict[str, Any] | None:
        task = self._tasks.get(job_id)
        if task is not None:
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=timeout)
            except (asyncio.TimeoutError, TimeoutError):
                pass
            except asyncio.CancelledError:
                pass
        return self.get_job(job_id)

    async def cancel_job(self, job_id: str) -> dict[str, Any] | None:
        job = self.get_job(job_id)
        if job is None or job["status"] in TERMINAL_STATUSES:
            return job
        event = self._cancel_events.get(job_id)
        if event is not None:
            event.set()
        if self._active_provider is not None:
            try:
                await self._active_provider.cancel_current()
            except Exception:
                pass
        task = self._tasks.get(job_id)
        if task is not None and not task.done():
            task.cancel()
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        row = self._db.fetchone("SELECT * FROM image_jobs WHERE id = ?", (job_id,))
        return self._job_dict(row) if row else None

    def list_jobs(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self._db.fetchall("SELECT * FROM image_jobs ORDER BY created_at DESC LIMIT ?", (max(1, min(limit, 100)),))
        return [self._job_dict(r) for r in rows]

    @staticmethod
    def _job_dict(row: Any) -> dict[str, Any]:
        data = dict(row)
        data["results"] = _parse_json(data.pop("results_json", None), [])
        data["settings"] = _parse_json(data.pop("settings_json", None), {})
        return data

    def _update_job(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        self._db.execute(
            f"UPDATE image_jobs SET {sets}, updated_at = datetime('now') WHERE id = ?",
            (*fields.values(), job_id),
        )

    # -- provider selection ------------------------------------------------

    def _provider_order(self, requested: str | None) -> tuple[list[str], bool]:
        """Return (ordered provider ids, allow_fallback)."""
        if requested and requested != "auto":
            return [requested], False
        order = [p for p in self._settings.image.provider_priority if p in self._providers]
        order += [p for p in self._providers if p not in order]
        return order, True

    async def provider_statuses(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for entry in self._catalogue.list():
            item = entry.to_dict()
            provider = self._providers.get(entry.id)
            if provider is not None:
                status = await provider.status()
                item["available"] = status.available
                item["status_message"] = status.message
                item["status_details"] = status.details
            else:
                item["available"] = False
                item["status_message"] = "No ZEUS adapter for this entry (catalogue only)"
                item["status_details"] = {}
            item["usage_today"] = self.quota_today(entry.id)
            out.append(item)
        # Browser provider has no single catalogue entry; surface it when sites exist.
        if self._catalogue.website_providers() and not any(i["id"] == "browser" for i in out):
            status = await self._providers["browser"].status()
            out.append(
                {
                    "id": "browser",
                    "name": "Website automation (user-added sites)",
                    "kind": "website",
                    "available": status.available,
                    "status_message": status.message,
                    "status_details": status.details,
                    "usage_today": self.quota_today("browser"),
                }
            )
        return out

    # -- quota -------------------------------------------------------------

    def quota_today(self, provider_id: str) -> int:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        row = self._db.fetchone("SELECT count FROM image_quota WHERE provider = ? AND day = ?", (provider_id, day))
        return int(row["count"]) if row else 0

    def _record_quota(self, provider_id: str) -> None:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self._db.execute(
            "INSERT INTO image_quota (provider, day, count) VALUES (?, ?, 1) "
            "ON CONFLICT(provider, day) DO UPDATE SET count = count + 1",
            (provider_id, day),
        )

    # -- library -----------------------------------------------------------

    def _save_library_image(
        self,
        *,
        job_id: str,
        gen: GeneratedImage,
        provider_id: str,
        prompt: str,
        enhanced_prompt: str | None,
        source_image_id: str | None,
        settings_payload: dict[str, Any],
    ) -> dict[str, Any]:
        image_id = uuid.uuid4().hex
        file_path = self.library_dir / f"{image_id}.{gen.ext}"
        file_path.write_bytes(gen.data)
        self._db.execute(
            "INSERT INTO image_library (id, job_id, prompt, enhanced_prompt, provider, model, width, height, ext, "
            "file_path, source_image_id, settings_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                image_id,
                job_id,
                prompt,
                enhanced_prompt,
                provider_id,
                gen.model,
                gen.width,
                gen.height,
                gen.ext,
                str(file_path),
                source_image_id,
                json.dumps(settings_payload),
            ),
        )
        self._record_quota(provider_id)
        return self.get_library_image(image_id)  # type: ignore[return-value]

    @staticmethod
    def _library_dict(row: Any) -> dict[str, Any]:
        data = dict(row)
        data["settings"] = _parse_json(data.pop("settings_json", None), {})
        data["aspect_ratio"] = f"{data.get('width')}x{data.get('height')}"
        return data

    def list_library(self, limit: int = 50, offset: int = 0, query: str | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        offset = max(0, offset)
        if query:
            rows = self._db.fetchall(
                "SELECT * FROM image_library WHERE prompt LIKE ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (f"%{query}%", limit, offset),
            )
        else:
            rows = self._db.fetchall(
                "SELECT * FROM image_library ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            )
        return [self._library_dict(r) for r in rows]

    def get_library_image(self, image_id: str) -> dict[str, Any] | None:
        row = self._db.fetchone("SELECT * FROM image_library WHERE id = ?", (image_id,))
        return self._library_dict(row) if row else None

    def delete_library_image(self, image_id: str) -> bool:
        row = self._db.fetchone("SELECT file_path FROM image_library WHERE id = ?", (image_id,))
        if row is None:
            return False
        self._db.execute("DELETE FROM image_library WHERE id = ?", (image_id,))
        try:
            Path(row["file_path"]).unlink(missing_ok=True)
        except Exception:
            pass
        return True

    # -- execution ---------------------------------------------------------

    def _resolve_source(self, job: dict[str, Any]) -> str | None:
        source_id = job.get("source_image_id")
        if source_id:
            item = self.get_library_image(source_id)
            if item is None:
                raise ProviderError(f"Source image {source_id} is not in the ZEUS Image Library")
            return item["file_path"]
        raw = self._source_paths.get(job["id"])
        if raw:
            from zeus.codebase import resolve_general_path

            return str(resolve_general_path(raw))
        return None

    async def _run_job(self, job_id: str) -> None:
        job = self.get_job(job_id)
        if job is None:
            return
        cancel_event = asyncio.Event()
        self._cancel_events[job_id] = cancel_event
        self._update_job(job_id, status="running", progress=0)
        results: list[dict[str, Any]] = []
        attempts: list[dict[str, Any]] = []
        used_provider: str | None = None
        settings_payload: dict[str, Any] = job.get("settings") or {}
        count = int(job.get("count") or 1)
        prompt = job.get("enhanced_prompt") or job["prompt"]
        try:
            source_path = self._resolve_source(job)
            order, allow_fallback = self._provider_order(settings_payload.get("provider"))
            statuses: dict[str, Any] = {}
            for index in range(count):
                if cancel_event.is_set():
                    raise ProviderCancelled("cancelled")
                seed = settings_payload.get("seed")
                image_seed = (int(seed) + index) if seed is not None else None
                request = ImageRequest(
                    prompt=prompt,
                    width=int(job.get("width") or 1024),
                    height=int(job.get("height") or 1024),
                    seed=image_seed,
                    source_image_path=source_path,
                    denoise=float(settings_payload.get("denoise", 0.75)),
                    site_id=settings_payload.get("site_id"),
                )
                image_done = False
                for provider_id in order:
                    provider = self._providers.get(provider_id)
                    if provider is None:
                        attempts.append({"provider": provider_id, "error": "unknown provider"})
                        continue
                    if source_path and not provider.supports_img2img:
                        attempts.append({"provider": provider_id, "error": "does not support image-to-image"})
                        continue
                    if provider_id not in statuses:
                        statuses[provider_id] = await provider.status()
                    status = statuses[provider_id]
                    if not status.available:
                        attempts.append({"provider": provider_id, "error": status.message or "unavailable"})
                        continue
                    self._active_provider = provider
                    try:
                        gen = await provider.generate(request, cancel_event)
                    except NeedsPromptError as exc:
                        self._update_job(
                            job_id,
                            status="failed",
                            error=f"permission required: {exc.payload.get('capability')}",
                            results_json=json.dumps({"needs_prompt": True, **exc.payload, "attempts": attempts}),
                        )
                        return
                    except ProviderCancelled:
                        raise
                    except ProviderTimeout as exc:
                        # May still be running upstream: never silently duplicate.
                        self._update_job(job_id, status="failed", error=str(exc), results_json=json.dumps({"attempts": attempts}))
                        return
                    except ProviderError as exc:
                        attempt: dict[str, Any] = {"provider": provider_id, "error": str(exc)}
                        retry_after = getattr(exc, "retry_after", None)
                        if retry_after is not None:
                            attempt["retry_after_seconds"] = round(float(retry_after), 1)
                        attempts.append(attempt)
                        if not allow_fallback:
                            break
                        continue
                    finally:
                        self._active_provider = None
                    saved = self._save_library_image(
                        job_id=job_id,
                        gen=gen,
                        provider_id=provider_id,
                        prompt=job["prompt"],
                        enhanced_prompt=job.get("enhanced_prompt"),
                        source_image_id=job.get("source_image_id"),
                        settings_payload=settings_payload,
                    )
                    results.append({**saved, "seed": image_seed})
                    used_provider = provider_id
                    image_done = True
                    break
                if not image_done:
                    detail = "; ".join(f"{a['provider']}: {a['error']}" for a in attempts[-len(order):])
                    self._update_job(
                        job_id,
                        status="failed",
                        error=f"No image provider could complete this request. {detail}".strip(),
                        results_json=json.dumps({"attempts": attempts}),
                    )
                    return
                self._update_job(job_id, progress=int(((index + 1) / count) * 100), results_json=json.dumps({"images": results, "attempts": attempts}))
            fallback_from = None
            if attempts and results:
                fallback_from = attempts[0]["provider"]
            self._update_job(
                job_id,
                status="completed",
                progress=100,
                provider=used_provider,
                model=results[0].get("model") if results else None,
                results_json=json.dumps({"images": results, "attempts": attempts, "fallback_from": fallback_from}),
            )
        except ProviderCancelled:
            self._update_job(job_id, status="cancelled", error="cancelled by user", results_json=json.dumps({"images": results, "attempts": attempts}))
        except ProviderError as exc:
            self._update_job(job_id, status="failed", error=str(exc), results_json=json.dumps({"attempts": attempts}))
        except asyncio.CancelledError:
            self._update_job(job_id, status="cancelled", error="cancelled by user", results_json=json.dumps({"images": results, "attempts": attempts}))
        except Exception as exc:  # keep the job row truthful on unexpected errors
            self._update_job(job_id, status="failed", error=f"unexpected error: {exc}", results_json=json.dumps({"attempts": attempts}))
        finally:
            self._cancel_events.pop(job_id, None)
            self._source_paths.pop(job_id, None)


_manager: ImageGenerationManager | None = None


def get_image_manager() -> ImageGenerationManager:
    global _manager
    if _manager is None:
        from zeus.config import get_settings
        from zeus.database import get_database

        settings = get_settings()
        db = get_database()
        catalogue = ProviderCatalogue(db)
        _manager = ImageGenerationManager(db, build_providers(settings, catalogue), catalogue, settings)
    return _manager
