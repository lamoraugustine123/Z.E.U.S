"""Image provider catalogue: verified built-in entries + user-added services.

Discovery (spec §4): services are recorded with their verified capabilities,
free-tier status and automation-permission status. Nothing is assumed from a
directory listing — entries whose capabilities cannot be verified stay
``unverified``. There's An AI For That is a discovery *resource* only; ZEUS
does not scrape it at runtime and does not depend on it.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

# 2026-12-11: Pollinations Classic API docs (github.com/pollinations APIDOCS)
# and a live HEAD probe from this machine both confirmed anonymous free
# image generation. Re-verify before relying on these notes long-term.
VERIFIED_ON = date(2026, 12, 11).isoformat()


@dataclass
class ProviderEntry:
    id: str
    name: str
    kind: str  # api | website | local
    website: str = ""
    supports_text_to_image: bool = False
    supports_image_to_image: bool = False
    supports_variations: bool = False
    free_tier: bool | None = None
    free_api: bool | None = None
    free_website: bool | None = None
    registration_required: bool | None = None
    usage_limits: str = ""
    api_docs_url: str = ""
    automation_permitted: bool | None = None  # website entries: user-attested / verified
    auth_required: bool = False
    limitations: str = ""
    last_verified: str = ""
    status: str = "unverified"  # verified | unverified | manual
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProviderEntry":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})


def builtin_catalog() -> dict[str, ProviderEntry]:
    """Providers ZEUS ships adapters for, with documentation-verified facts."""
    return {
        "pollinations": ProviderEntry(
            id="pollinations",
            name="Pollinations Classic API",
            kind="api",
            website="https://pollinations.ai",
            supports_text_to_image=True,
            supports_image_to_image=False,
            supports_variations=True,  # via different seeds, paced by free-tier limits
            free_tier=True,
            free_api=True,
            free_website=True,
            registration_required=False,
            usage_limits="Anonymous: one image at a time, at least 45s apart per IP; 402 + Retry-After beyond the limit",
            api_docs_url="https://github.com/pollinations/pollinations/blob/master/APIDOCS.md",
            auth_required=False,
            limitations="JPEG with small logo; max ~768px; best-effort availability, limits can change",
            last_verified=VERIFIED_ON,
            status="verified",
        ),
        "huggingface": ProviderEntry(
            id="huggingface",
            name="Hugging Face Inference Providers",
            kind="api",
            website="https://huggingface.co",
            supports_text_to_image=True,
            supports_image_to_image=False,
            supports_variations=True,
            free_tier=True,
            free_api=None,  # finite monthly credits; usage beyond them is billed to the token owner
            registration_required=True,
            usage_limits="Monthly included credits are finite and account-dependent; routed requests beyond credits are billed to the HF account (provider disabled unless you configure a token + model)",
            api_docs_url="https://huggingface.co/docs/inference-providers/tasks/text-to-image",
            auth_required=True,
            limitations="Requires your HF token and an explicit model id; ZEUS never buys credits or upgrades accounts",
            last_verified=VERIFIED_ON,
            status="verified",
        ),
        "comfyui": ProviderEntry(
            id="comfyui",
            name="ComfyUI (local)",
            kind="local",
            website="https://github.com/Comfy-Org/ComfyUI",
            supports_text_to_image=True,
            supports_image_to_image=True,
            supports_variations=True,
            free_tier=True,
            free_api=True,
            free_website=False,
            registration_required=False,
            usage_limits="Bounded by local CPU/RAM; no download of models by ZEUS",
            api_docs_url="https://docs.comfy.org/",
            auth_required=False,
            limitations="Only works when a ComfyUI server is already running with a checkpoint installed; CPU generation is slow",
            last_verified=VERIFIED_ON,
            status="verified",
        ),
    }


class ProviderCatalogue:
    """Built-in verified entries merged with user-added entries from the DB."""

    def __init__(self, db: Any) -> None:
        self._db = db
        self._entries: dict[str, ProviderEntry] = builtin_catalog()
        self._load_manual()

    def _load_manual(self) -> None:
        try:
            rows = self._db.fetchall("SELECT entry_json FROM image_providers")
        except Exception:
            return
        for row in rows:
            try:
                entry = ProviderEntry.from_dict(json.loads(row["entry_json"]))
            except Exception:
                continue
            self._entries[entry.id] = entry

    def list(self) -> list[ProviderEntry]:
        return sorted(self._entries.values(), key=lambda e: (e.kind, e.name))

    def get(self, provider_id: str) -> ProviderEntry | None:
        return self._entries.get(provider_id)

    def website_providers(self) -> list[ProviderEntry]:
        """User-added website services ZEUS may automate (explicitly permitted)."""
        return [
            e for e in self._entries.values()
            if e.kind == "website" and e.automation_permitted is True
        ]

    def add_or_update(self, entry: ProviderEntry) -> ProviderEntry:
        entry.status = "manual"
        entry.last_verified = date.today().isoformat()
        self._entries[entry.id] = entry
        self._db.execute(
            "INSERT INTO image_providers (id, entry_json, updated_at) VALUES (?, ?, datetime('now')) "
            "ON CONFLICT(id) DO UPDATE SET entry_json = excluded.entry_json, updated_at = datetime('now')",
            (entry.id, json.dumps(entry.to_dict())),
        )
        return entry

    def delete(self, provider_id: str) -> bool:
        if provider_id not in self._entries or provider_id in builtin_catalog():
            return False
        del self._entries[provider_id]
        self._db.execute("DELETE FROM image_providers WHERE id = ?", (provider_id,))
        return True
