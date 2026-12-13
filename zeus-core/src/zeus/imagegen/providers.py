"""Image provider adapters (spec §5–§8).

Every adapter implements one generate() call returning one image. Isolation
rule: credentials live only in backend settings and are never put in URLs
that get logged, returned to the frontend, or written to the library.
"""

from __future__ import annotations

import asyncio
import io
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx


class ProviderError(Exception):
    """Provider failed in a way that allows falling back to another provider."""


class ProviderUnavailable(ProviderError):
    pass


class ProviderAuthError(ProviderError):
    pass


class ProviderQuotaError(ProviderError):
    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class ProviderTimeout(ProviderError):
    """The request may still be running upstream — must NOT be duplicated."""


class ProviderCancelled(ProviderError):
    pass


class NeedsPromptError(Exception):
    """A sub-capability (e.g. browser.run) still needs the user's grant."""

    def __init__(self, payload: dict[str, Any]):
        super().__init__(payload.get("description", "Permission required"))
        self.payload = payload


@dataclass
class ImageRequest:
    prompt: str
    width: int = 1024
    height: int = 1024
    seed: int | None = None
    source_image_path: str | None = None  # set => image-to-image
    denoise: float = 0.75
    site_id: str | None = None  # browser provider: chosen catalogue entry


@dataclass
class GeneratedImage:
    data: bytes
    ext: str
    width: int
    height: int
    model: str = ""
    provider_job_id: str = ""


@dataclass
class ProviderStatus:
    provider_id: str
    available: bool
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)


def validate_image(data: bytes) -> tuple[str, int, int]:
    """Verify bytes are a real image; return (ext, width, height)."""
    if not data:
        raise ProviderError("Provider returned an empty response")
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").lower()
            ext = {"jpeg": "jpg", "png": "png", "webp": "webp", "gif": "gif"}.get(fmt, "")
            if not ext:
                raise ProviderError(f"Unsupported image format returned by provider: {fmt or 'unknown'}")
            return ext, img.width, img.height
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(f"Provider response was not a valid image: {exc}") from exc


class BaseProvider:
    id: str = "base"
    supports_img2img: bool = False

    async def status(self) -> ProviderStatus:
        return ProviderStatus(self.id, True)

    async def generate(self, request: ImageRequest, cancel_event: asyncio.Event | None = None) -> GeneratedImage:
        raise NotImplementedError

    async def cancel_current(self) -> None:
        return None


def _retry_after(resp: httpx.Response) -> float | None:
    raw = resp.headers.get("Retry-After")
    if raw:
        try:
            return float(raw)
        except ValueError:
            return None
    return None


class PollinationsProvider(BaseProvider):
    """Anonymous Classic API (verified 2026-12-11): free, no key required.

    GET https://image.pollinations.ai/prompt/{prompt}?width&height&seed
    Free pacing: one image at a time, >=45s apart per IP (anonymous only).
    """

    id = "pollinations"
    supports_img2img = False
    _ANON_PACING_SECONDS = 45.0

    def __init__(self, api_key: str | None = None, timeout: float = 240.0):
        self._api_key = api_key
        self._timeout = timeout
        self._last_request_at: float = 0.0

    @property
    def _paced(self) -> bool:
        return not self._api_key

    async def status(self) -> ProviderStatus:
        remaining = 0.0
        if self._paced and self._last_request_at:
            remaining = max(0.0, self._ANON_PACING_SECONDS - (time.monotonic() - self._last_request_at))
        return ProviderStatus(
            self.id,
            True,
            "Anonymous free tier (1 image per 45s)" if self._paced else "API key configured",
            {"retry_after_seconds": round(remaining, 1)} if remaining else {},
        )

    async def generate(self, request: ImageRequest, cancel_event: asyncio.Event | None = None) -> GeneratedImage:
        if request.source_image_path:
            raise ProviderError("Pollinations anonymous API does not support image-to-image in ZEUS; use local ComfyUI")
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderCancelled("cancelled")
        if self._paced and self._last_request_at:
            wait = self._ANON_PACING_SECONDS - (time.monotonic() - self._last_request_at)
            if wait > 0:
                raise ProviderQuotaError(
                    f"Pollinations free tier allows one image every 45 seconds; next slot in {wait:.0f}s",
                    retry_after=wait,
                )
        width, height = request.width, request.height
        longest = max(width, height)
        if longest > 768:
            scale = 768 / longest
            width, height = max(64, int(width * scale)), max(64, int(height * scale))
        params: dict[str, Any] = {"width": width, "height": height}
        if request.seed is not None:
            params["seed"] = request.seed
        url = f"https://image.pollinations.ai/prompt/{quote(request.prompt, safe='')}"
        # No Accept: image/* — with a browser-like Accept, Pollinations answers
        # quota/overload errors with a 503 error-card *image*; without it,
        # scripts get a structured JSON error we can classify.
        headers = {"User-Agent": "ZEUS-imagegen/1.0"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        self._last_request_at = time.monotonic()
        resp: httpx.Response | None = None
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
                    resp = await client.get(url, params=params, headers=headers)
            except httpx.TimeoutException as exc:
                raise ProviderTimeout("Pollinations timed out; the image may still have been generated") from exc
            except httpx.HTTPError as exc:
                raise ProviderError(f"Pollinations request failed: {exc}") from exc
            if resp.status_code == 503 and attempt == 0 and "SERVICE_UNAVAILABLE" in resp.text[:500]:
                # Classic API at its global limit: it tells us when to retry.
                wait = _retry_after(resp)
                if wait is None:
                    import re

                    m = re.search(r"[Rr]etry after (\d+)s", resp.text)
                    wait = float(m.group(1)) if m else 10.0
                await asyncio.sleep(min(wait, 20.0))
                continue
            break
        assert resp is not None
        if resp.status_code in (402, 429):
            raise ProviderQuotaError(
                "Pollinations free quota reached for this IP/window",
                retry_after=_retry_after(resp),
            )
        if resp.status_code == 401 or resp.status_code == 403:
            raise ProviderAuthError(f"Pollinations rejected the request (HTTP {resp.status_code})")
        if resp.status_code != 200:
            # Even a 503 here can carry a JSON FREE_LIMIT body; classify it.
            if "FREE_LIMIT" in resp.text[:500]:
                raise ProviderQuotaError(
                    "Pollinations free limit reached (1 image every 45 seconds)",
                    retry_after=_retry_after(resp) or self._ANON_PACING_SECONDS,
                )
            detail = ""
            try:
                import json as _json

                detail = str((_json.loads(resp.text) or {}).get("error", {}).get("message", ""))[:160]
            except Exception:
                pass
            raise ProviderError(f"Pollinations returned HTTP {resp.status_code}" + (f": {detail}" if detail else ""))
        ext, w, h = validate_image(resp.content)
        return GeneratedImage(data=resp.content, ext=ext, width=w, height=h, model="pollinations-classic")


class HuggingFaceProvider(BaseProvider):
    """HF Inference Providers text-to-image (token + explicit model required).

    Enabled only when the user configures both. Routed requests spend the
    account's monthly credits first and are billed beyond them, so ZEUS
    treats a configured token as the owner's explicit opt-in and never
    buys credits or upgrades the account itself.
    """

    id = "huggingface"
    supports_img2img = False

    def __init__(self, token: str | None = None, model: str = "", timeout: float = 240.0):
        self._token = token
        self._model = model
        self._timeout = timeout

    async def status(self) -> ProviderStatus:
        if not self._token:
            return ProviderStatus(self.id, False, "No Hugging Face token configured (ZEUS_IMAGE_HUGGINGFACE_TOKEN)")
        if not self._model:
            return ProviderStatus(self.id, False, "No Hugging Face image model configured (ZEUS_IMAGE_HUGGINGFACE_MODEL)")
        return ProviderStatus(self.id, True, f"Model {self._model} via Inference Providers", {"model": self._model})

    async def generate(self, request: ImageRequest, cancel_event: asyncio.Event | None = None) -> GeneratedImage:
        if request.source_image_path:
            raise ProviderError("Hugging Face text-to-image endpoint does not accept a reference image in ZEUS; use local ComfyUI")
        if not self._token or not self._model:
            raise ProviderUnavailable("Hugging Face provider is not configured (token/model)")
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderCancelled("cancelled")
        url = f"https://router.huggingface.co/hf-inference/models/{self._model}"
        payload = {
            "inputs": request.prompt,
            "parameters": {"negative_prompt": "", "width": request.width, "height": request.height},
        }
        if request.seed is not None:
            payload["parameters"]["seed"] = request.seed
        try:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
                resp = await client.post(url, json=payload, headers={"Authorization": f"Bearer {self._token}"})
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("Hugging Face timed out; the image may still have been generated") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Hugging Face request failed: {exc}") from exc
        if resp.status_code in (402, 429):
            raise ProviderQuotaError("Hugging Face monthly credits/quota exhausted for this account", retry_after=_retry_after(resp))
        if resp.status_code in (401, 403):
            raise ProviderAuthError(f"Hugging Face rejected the token (HTTP {resp.status_code})")
        if resp.status_code != 200:
            raise ProviderError(f"Hugging Face returned HTTP {resp.status_code}: {resp.text[:200]}")
        ext, w, h = validate_image(resp.content)
        return GeneratedImage(data=resp.content, ext=ext, width=w, height=h, model=self._model)


def _comfy_workflow(
    *,
    checkpoint: str,
    prompt: str,
    width: int,
    height: int,
    seed: int,
    source_image_name: str | None = None,
    denoise: float = 0.75,
    negative: str = "",
) -> dict[str, Any]:
    workflow: dict[str, Any] = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": 20,
                "cfg": 7.0,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": denoise if source_image_name else 1.0,
                "model": ["1", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["7", 0] if source_image_name else ["4", 0],
            },
        },
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": "zeus", "images": ["6", 0]}},
    }
    if source_image_name:
        workflow["9"] = {"class_type": "LoadImage", "inputs": {"image": source_image_name}}
        workflow["7"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["9", 0], "vae": ["1", 2]}}
    return workflow


class ComfyUIProvider(BaseProvider):
    """Local ComfyUI via its supported HTTP API. CPU-first (spec §7):
    detects reachability/checkpoints, never downloads models, never starts
    a server ZEUS was not pointed at."""

    id = "comfyui"
    supports_img2img = True

    def __init__(self, base_url: str = "http://127.0.0.1:8188", model: str = "", timeout: float = 900.0):
        self._base = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self.current_prompt_id: str | None = None

    async def _get(self, client: httpx.AsyncClient, path: str, **kw: Any) -> httpx.Response:
        return await client.get(f"{self._base}{path}", **kw)

    async def _checkpoints(self, client: httpx.AsyncClient) -> list[str]:
        resp = await self._get(client, "/object_info/CheckpointLoaderSimple", timeout=15)
        if resp.status_code != 200:
            return []
        try:
            info = resp.json()["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
            return [str(c) for c in info]
        except Exception:
            return []

    async def status(self) -> ProviderStatus:
        try:
            async with httpx.AsyncClient(timeout=5, follow_redirects=True) as client:
                resp = await self._get(client, "/system_stats")
                if resp.status_code != 200:
                    return ProviderStatus(self.id, False, f"ComfyUI returned HTTP {resp.status_code}")
                stats = resp.json()
                checkpoints = await self._checkpoints(client)
        except Exception:
            return ProviderStatus(self.id, False, f"ComfyUI not reachable at {self._base}")
        devices = stats.get("devices") or []
        system = stats.get("system") or {}
        details = {
            "url": self._base,
            "device": (devices[0].get("name") if devices else "cpu"),
            "ram_total": system.get("ram_total"),
            "checkpoints": checkpoints[:10],
        }
        if not checkpoints:
            return ProviderStatus(self.id, False, "ComfyUI reachable but no checkpoint model is installed", details)
        return ProviderStatus(self.id, True, f"{len(checkpoints)} checkpoint(s) installed", details)

    async def cancel_current(self) -> None:
        if not self.current_prompt_id:
            return
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                await client.post(f"{self._base}/interrupt")
        except Exception:
            pass

    async def generate(self, request: ImageRequest, cancel_event: asyncio.Event | None = None) -> GeneratedImage:
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderCancelled("cancelled")
        try:
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                checkpoints = await self._checkpoints(client)
                if self._model and self._model in checkpoints:
                    checkpoint = self._model
                elif checkpoints:
                    checkpoint = checkpoints[0]
                else:
                    raise ProviderUnavailable("ComfyUI has no installed checkpoint model")
                source_name = None
                if request.source_image_path:
                    src = Path(request.source_image_path)
                    if not src.exists():
                        raise ProviderError(f"Source image not found: {src}")
                    up = await client.post(
                        f"{self._base}/upload/image",
                        files={"image": (src.name, src.read_bytes())},
                        data={"overwrite": "true"},
                    )
                    if up.status_code != 200:
                        raise ProviderError(f"ComfyUI image upload failed (HTTP {up.status_code})")
                    source_name = up.json().get("name") or src.name
                seed = request.seed if request.seed is not None else int(uuid.uuid4().int % 2**31)
                workflow = _comfy_workflow(
                    checkpoint=checkpoint,
                    prompt=request.prompt,
                    width=request.width,
                    height=request.height,
                    seed=seed,
                    source_image_name=source_name,
                    denoise=request.denoise,
                )
                client_id = uuid.uuid4().hex
                resp = await client.post(f"{self._base}/prompt", json={"prompt": workflow, "client_id": client_id})
                if resp.status_code != 200:
                    raise ProviderError(f"ComfyUI rejected the workflow (HTTP {resp.status_code}): {resp.text[:200]}")
                prompt_id = str(resp.json().get("prompt_id") or "")
                if not prompt_id:
                    raise ProviderError("ComfyUI did not return a prompt_id")
                self.current_prompt_id = prompt_id
                deadline = time.monotonic() + self._timeout
                history_entry = None
                while time.monotonic() < deadline:
                    if cancel_event is not None and cancel_event.is_set():
                        await self.cancel_current()
                        raise ProviderCancelled("cancelled while ComfyUI was generating")
                    await asyncio.sleep(2)
                    h = await client.get(f"{self._base}/history/{prompt_id}", timeout=15)
                    if h.status_code == 200:
                        entry = (h.json() or {}).get(prompt_id)
                        if entry:
                            history_entry = entry
                            break
                if history_entry is None:
                    raise ProviderTimeout(
                        f"ComfyUI job {prompt_id} was still running after {self._timeout:.0f}s; "
                        "ZEUS will not duplicate it automatically"
                    )
                outputs = ((history_entry.get("outputs") or {}).get("8") or {}).get("images") or []
                if not outputs:
                    raise ProviderError(f"ComfyUI job {prompt_id} finished without image output")
                first = outputs[0]
                view = await client.get(
                    f"{self._base}/view",
                    params={"filename": first.get("filename", ""), "subfolder": first.get("subfolder", ""), "type": first.get("type", "output")},
                    timeout=60,
                )
                if view.status_code != 200:
                    raise ProviderError(f"ComfyUI output download failed (HTTP {view.status_code})")
                ext, w, hgt = validate_image(view.content)
                return GeneratedImage(data=view.content, ext=ext, width=w, height=hgt, model=checkpoint, provider_job_id=prompt_id)
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("ComfyUI request timed out; the job may still be running there") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"ComfyUI request failed: {exc}") from exc
        finally:
            self.current_prompt_id = None


class BrowserSiteProvider(BaseProvider):
    """Free-website automation via ZEUS's existing browser-use runner.

    Only catalogue entries the user added with automation explicitly
    permitted are eligible. The runner drives the visible ZEUS browser;
    login/captcha/paywall steps are always left to the user — ZEUS stops
    and reports instead of circumventing anything (spec §6).
    """

    id = "browser"
    supports_img2img = False

    def __init__(self, catalogue: Any, timeout: float = 900.0):
        self._catalogue = catalogue
        self._timeout = timeout

    async def status(self) -> ProviderStatus:
        sites = self._catalogue.website_providers()
        if not sites:
            return ProviderStatus(self.id, False, "No automation-permitted website added (Settings → Images or POST /images/providers/manual)")
        try:
            import browser_use  # noqa: F401
        except Exception:
            return ProviderStatus(self.id, False, "browser-use is not installed")
        return ProviderStatus(
            self.id,
            True,
            f"{len(sites)} eligible website(s): " + ", ".join(s.name for s in sites),
            {"sites": [s.id for s in sites]},
        )

    async def generate(self, request: ImageRequest, cancel_event: asyncio.Event | None = None) -> GeneratedImage:
        if request.source_image_path:
            raise ProviderError("ZEUS website automation does not upload reference images; use local ComfyUI for image-to-image")
        sites = self._catalogue.website_providers()
        site = next((s for s in sites if s.id == request.site_id), sites[0] if sites else None)
        if site is None:
            raise ProviderUnavailable("No automation-permitted image website is configured")

        from zeus.utils.security import CAPABILITY_DESCRIPTIONS, get_permission_manager

        pm = get_permission_manager()
        if not pm.check("browser.run"):
            raise NeedsPromptError(
                {
                    "error": "Permission required: browser.run",
                    "needs_prompt": True,
                    "capability": "browser.run",
                    "description": CAPABILITY_DESCRIPTIONS.get("browser.run", ""),
                    "high_risk": pm.is_high_risk("browser.run"),
                    "previously_denied": pm.is_denied("browser.run"),
                }
            )

        downloads = Path.home() / "Downloads"
        since = time.time() - 5
        task = (
            f"Open {site.website} and generate ONE image on it. "
            f"Image prompt: {request.prompt}\n"
            "Rules: if a login is required, STOP and report that manual login is needed — do not enter "
            "credentials. If a CAPTCHA, paywall, purchase, subscription or credit requirement appears, "
            "STOP and report it — never bypass it. If the site's terms or UI prohibit automation, STOP "
            "and report that. Otherwise enter the prompt, start generation, wait for the result, and "
            f"download/save the generated image into {downloads}. Do not submit any unrelated forms."
        )
        from zeus.plugins.browser import BrowserPlugin

        result = await BrowserPlugin()._run_browser(task, max_steps=60, timeout=int(self._timeout))
        if isinstance(result, dict) and result.get("needs_prompt"):
            raise NeedsPromptError(result)
        if isinstance(result, dict) and result.get("error"):
            raise ProviderError(f"Website automation failed ({site.name}): {result['error']}")
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderCancelled("cancelled")

        candidates = []
        if downloads.exists():
            for path in downloads.rglob("*"):
                if path.is_file() and path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and path.stat().st_mtime >= since:
                    candidates.append(path)
        if not candidates:
            raise ProviderError(
                f"Website ({site.name}) finished without a downloaded image in {downloads}; "
                "the site workflow may have changed — ZEUS cannot retrieve the result automatically"
            )
        newest = max(candidates, key=lambda p: p.stat().st_mtime)
        data = newest.read_bytes()
        ext, w, h = validate_image(data)
        return GeneratedImage(data=data, ext=ext, width=w, height=h, model=site.name, provider_job_id=site.id)


def build_providers(settings: Any, catalogue: Any) -> dict[str, BaseProvider]:
    img = settings.image
    return {
        "pollinations": PollinationsProvider(api_key=img.pollinations_api_key, timeout=img.image_timeout),
        "huggingface": HuggingFaceProvider(token=img.huggingface_token, model=img.huggingface_model, timeout=img.image_timeout),
        "browser": BrowserSiteProvider(catalogue, timeout=max(img.image_timeout, 600.0)),
        "comfyui": ComfyUIProvider(base_url=img.comfyui_url, model=img.comfyui_model, timeout=img.comfyui_timeout),
    }
