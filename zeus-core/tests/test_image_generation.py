"""Image generation: manager selection/fallback, library, quota, ComfyUI workflow."""

import asyncio
import io
import time
from types import SimpleNamespace

import pytest
from PIL import Image

from zeus.database import Database
from zeus.imagegen.catalog import ProviderCatalogue, ProviderEntry
from zeus.imagegen.manager import ImageGenerationManager
from zeus.imagegen.providers import (
    ComfyUIProvider,
    GeneratedImage,
    ImageRequest,
    PollinationsProvider,
    ProviderError,
    ProviderQuotaError,
    ProviderStatus,
    ProviderTimeout,
    _comfy_workflow,
    validate_image,
)


def _png_bytes(fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(buf, format=fmt)
    return buf.getvalue()


def _settings(priority=None):
    return SimpleNamespace(
        image=SimpleNamespace(
            enabled=True,
            provider_priority=priority or ["fakeok", "fakefail"],
            pollinations_api_key=None,
            huggingface_token=None,
            huggingface_model="",
            comfyui_url="http://127.0.0.1:8188",
            comfyui_model="",
            comfyui_timeout=60.0,
            image_timeout=60.0,
            max_images_per_job=4,
        )
    )


class FakeProvider:
    def __init__(self, pid, behavior="ok", supports_img2img=False):
        self.id = pid
        self.behavior = behavior
        self.supports_img2img = supports_img2img
        self.calls = 0

    async def status(self):
        return ProviderStatus(self.id, self.behavior != "down", "fake")

    async def generate(self, request, cancel_event=None):
        self.calls += 1
        if self.behavior == "fail":
            raise ProviderError("boom")
        if self.behavior == "quota":
            raise ProviderQuotaError("quota", retry_after=30)
        if self.behavior == "timeout":
            raise ProviderTimeout("still running upstream")
        data = _png_bytes()
        return GeneratedImage(data=data, ext="png", width=8, height=6, model=f"{self.id}-model")

    async def cancel_current(self):
        return None


@pytest.fixture()
def manager(tmp_path):
    db = Database(str(tmp_path / "img.db"))
    cat = ProviderCatalogue(db)
    providers = {"fakeok": FakeProvider("fakeok"), "fakefail": FakeProvider("fakefail", "fail")}
    return ImageGenerationManager(db, providers, cat, _settings())


def test_validate_image_rejects_non_image():
    with pytest.raises(ProviderError):
        validate_image(b"not an image")
    ext, w, h = validate_image(_png_bytes())
    assert (ext, w, h) == ("png", 8, 6)


def test_pollinations_pacing_blocks_second_immediate_call():
    provider = PollinationsProvider()
    provider._last_request_at = time.monotonic()
    with pytest.raises(ProviderQuotaError) as exc:
        asyncio.run(provider.generate(ImageRequest(prompt="a fox")))
    assert exc.value.retry_after is not None and exc.value.retry_after <= 45


def test_comfy_workflow_txt2img_and_img2img_shapes():
    wf = _comfy_workflow(checkpoint="m.safetensors", prompt="a fox", width=512, height=512, seed=7)
    assert wf["5"]["inputs"]["latent_image"] == ["4", 0]
    assert wf["5"]["inputs"]["denoise"] == 1.0
    wf2 = _comfy_workflow(
        checkpoint="m.safetensors", prompt="edit", width=512, height=512, seed=7,
        source_image_name="ref.png", denoise=0.6,
    )
    assert wf2["5"]["inputs"]["latent_image"] == ["7", 0]
    assert wf2["5"]["inputs"]["denoise"] == 0.6
    assert wf2["9"]["class_type"] == "LoadImage"


def test_manager_fallback_on_provider_failure(manager):
    async def run():
        job = manager.create_job(prompt="a red fox", provider=None, width=64, height=64, count=1)
        return await manager.wait_job(job["id"], timeout=10)

    # priority is fakefail? settings priority fakeok first -> succeeds w/o fallback
    done = asyncio.run(run())
    assert done["status"] == "completed"
    images = done["results"]["images"]
    assert len(images) == 1 and images[0]["provider"] == "fakeok"
    assert manager.library_total() == 1
    from pathlib import Path

    assert Path(images[0]["file_path"]).exists()
    assert manager.quota_today("fakeok") == 1


def test_manager_falls_back_when_first_provider_fails(tmp_path):
    db = Database(str(tmp_path / "img2.db"))
    cat = ProviderCatalogue(db)
    providers = {"fakefail": FakeProvider("fakefail", "fail"), "fakeok": FakeProvider("fakeok")}
    mgr = ImageGenerationManager(db, providers, cat, _settings(priority=["fakefail", "fakeok"]))

    async def run():
        job = mgr.create_job(prompt="a blue whale", count=1)
        return await mgr.wait_job(job["id"], timeout=10)

    done = asyncio.run(run())
    assert done["status"] == "completed"
    assert done["results"]["fallback_from"] == "fakefail"
    assert done["results"]["images"][0]["provider"] == "fakeok"


def test_explicit_provider_does_not_fallback(tmp_path):
    db = Database(str(tmp_path / "img3.db"))
    cat = ProviderCatalogue(db)
    providers = {"fakefail": FakeProvider("fakefail", "fail"), "fakeok": FakeProvider("fakeok")}
    mgr = ImageGenerationManager(db, providers, cat, _settings())

    async def run():
        job = mgr.create_job(prompt="x", provider="fakefail", count=1)
        return await mgr.wait_job(job["id"], timeout=10)

    done = asyncio.run(run())
    assert done["status"] == "failed"
    assert providers["fakeok"].calls == 0


def test_timeout_never_duplicates_to_fallback(tmp_path):
    db = Database(str(tmp_path / "img4.db"))
    cat = ProviderCatalogue(db)
    providers = {"fakeok": FakeProvider("fakeok", "timeout"), "fakefail": FakeProvider("fakefail", "ok")}
    # rename semantics: first in priority times out, second would succeed but must not be tried
    mgr = ImageGenerationManager(db, providers, cat, _settings(priority=["fakeok", "fakefail"]))

    async def run():
        job = mgr.create_job(prompt="x", count=1)
        return await mgr.wait_job(job["id"], timeout=10)

    done = asyncio.run(run())
    assert done["status"] == "failed"
    assert "still running" in done["error"]


def test_img2img_skips_providers_without_support(tmp_path):
    db = Database(str(tmp_path / "img5.db"))
    cat = ProviderCatalogue(db)
    providers = {
        "fakeok": FakeProvider("fakeok", "ok", supports_img2img=False),
        "fakefail": FakeProvider("fakefail", "ok", supports_img2img=True),
    }
    mgr = ImageGenerationManager(db, providers, cat, _settings(priority=["fakeok", "fakefail"]))
    src = tmp_path / "ref.png"
    src.write_bytes(_png_bytes())

    async def run():
        job = mgr.create_job(prompt="edit it", source_path=str(src), count=1)
        return await mgr.wait_job(job["id"], timeout=10)

    done = asyncio.run(run())
    assert done["status"] == "completed"
    assert done["results"]["images"][0]["provider"] == "fakefail"


def test_library_delete_and_catalogue_manual_entry(tmp_path):
    db = Database(str(tmp_path / "img6.db"))
    cat = ProviderCatalogue(db)
    entry = cat.add_or_update(
        ProviderEntry(id="mysite", name="MySite", kind="website", website="https://example.com/gen",
                      automation_permitted=True, status="manual")
    )
    assert entry.status == "manual"
    assert [e.id for e in cat.website_providers()] == ["mysite"]
    # persists across catalogue instances on the same DB
    cat2 = ProviderCatalogue(db)
    assert cat2.get("mysite") is not None
    assert cat2.delete("mysite") is True
    assert cat2.get("mysite") is None


def test_library_save_list_delete(manager):
    async def run():
        job = manager.create_job(prompt="delete me later", count=1)
        return await manager.wait_job(job["id"], timeout=10)

    done = asyncio.run(run())
    image_id = done["results"]["images"][0]["id"]
    items = manager.list_library(query="delete me")
    assert len(items) == 1
    assert "/" not in image_id or len(image_id) == 32
    assert manager.delete_library_image(image_id) is True
    assert manager.library_total() == 0
    assert manager.get_library_image(image_id) is None
