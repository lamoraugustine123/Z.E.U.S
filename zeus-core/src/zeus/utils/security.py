"""Capability-based permission system for automation actions."""

from __future__ import annotations

from enum import Enum
from typing import Any

# Capability strings mapped to automation domains
CAPABILITIES = {
    "filesystem.read",
    "filesystem.write",
    "filesystem.delete",
    "apps.launch",
    "apps.control",
    "windows.manage",
    "clipboard.read",
    "clipboard.write",
    "input.simulate",
    "shell.execute",
    "code.edit",
    "browser.run",
    "image.generate",
}

# Capability -> description for UI prompts
CAPABILITY_DESCRIPTIONS = {
    "filesystem.read": "Read files and directories",
    "filesystem.write": "Create and modify files",
    "filesystem.delete": "Delete files and directories",
    "apps.launch": "Launch applications",
    "apps.control": "Focus and close applications",
    "windows.manage": "Manage windows (list, focus, resize)",
    "clipboard.read": "Read clipboard contents",
    "clipboard.write": "Write to clipboard",
    "input.simulate": "Simulate keyboard and mouse input",
    "shell.execute": "Execute shell commands",
    "code.edit": "Edit ZEUS source code (targeted replacements, repo-confined)",
    "browser.run": "Run browser automation tasks (form filling, data extraction, navigation)",
    "image.generate": "Generate images (sends your prompt to the selected free/local image provider)",
}

# High-risk capabilities that always require explicit confirmation
HIGH_RISK = {
    "filesystem.delete",
    "shell.execute",
    "input.simulate",
    "apps.control",
    "code.edit",
    "browser.run",
}


class PermissionState(Enum):
    GRANTED = "granted"
    DENIED = "denied"
    PROMPT = "prompt"


class PermissionManager:
    def __init__(
        self,
        require_confirmation: bool = True,
        initial: dict[str, PermissionState] | None = None,
        on_change: Any | None = None,
    ) -> None:
        self.require_confirmation = require_confirmation
        self._decisions: dict[str, PermissionState] = dict(initial or {})
        self._on_change = on_change

    def _notify(self, capability: str) -> None:
        if self._on_change is not None:
            try:
                self._on_change(capability, self._decisions[capability])
            except Exception:
                pass

    def check(self, capability: str) -> bool:
        if capability not in CAPABILITIES:
            raise ValueError(f"Unknown capability: {capability}")
        state = self._decisions.get(capability)
        if state == PermissionState.GRANTED:
            return True
        if state == PermissionState.DENIED:
            return False
        # Undecided -> prompt (denied by default until confirmed)
        return False

    def grant(self, capability: str) -> None:
        self._decisions[capability] = PermissionState.GRANTED
        self._notify(capability)

    def deny(self, capability: str) -> None:
        self._decisions[capability] = PermissionState.DENIED
        self._notify(capability)

    def state(self, capability: str) -> PermissionState:
        if capability not in CAPABILITIES:
            raise ValueError(f"Unknown capability: {capability}")
        return self._decisions.get(capability, PermissionState.PROMPT)

    def is_denied(self, capability: str) -> bool:
        return self.state(capability) == PermissionState.DENIED

    def needs_prompt(self, capability: str) -> bool:
        """True whenever the capability is not currently granted.

        An earlier denial does not suppress future asks: each new user
        request that needs the capability prompts again, so the user can
        turn it on from the prompt. Nothing executes without a grant.
        """
        return self.state(capability) != PermissionState.GRANTED

    def is_high_risk(self, capability: str) -> bool:
        return capability in HIGH_RISK

    def require_confirmation_for(self, capability: str) -> bool:
        return self.require_confirmation or self.is_high_risk(capability)

# Singleton permission manager

_perm_manager: PermissionManager | None = None

_PERMISSIONS_SETTING_KEY = "zeus.permissions.v1"


def get_permission_manager() -> PermissionManager:
    """Singleton manager whose decisions persist in the settings table, so a
    grant made in the UI (or Settings) survives backend restarts. Falls back
    to in-memory decisions if the database is unavailable."""
    global _perm_manager
    if _perm_manager is None:
        import json

        initial: dict[str, PermissionState] = {}
        db = None
        try:
            from zeus.database import get_database

            db = get_database()
            raw = db.get_setting(_PERMISSIONS_SETTING_KEY)
            if raw:
                for cap, value in json.loads(raw).items():
                    if cap in CAPABILITIES:
                        try:
                            initial[cap] = PermissionState(value)
                        except ValueError:
                            pass
        except Exception:
            db = None
            initial = {}

        manager = PermissionManager(initial=initial)

        if db is not None:

            def _persist(capability: str, state: PermissionState, _mgr: PermissionManager = manager, _db: Any = db) -> None:
                _db.set_setting(
                    _PERMISSIONS_SETTING_KEY,
                    json.dumps({cap: s.value for cap, s in _mgr._decisions.items()}),
                )

            manager._on_change = _persist

        _perm_manager = manager
    return _perm_manager
