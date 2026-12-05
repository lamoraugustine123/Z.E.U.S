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
}

# High-risk capabilities that always require explicit confirmation
HIGH_RISK = {
    "filesystem.delete",
    "shell.execute",
    "input.simulate",
    "apps.control",
}


class PermissionState(Enum):
    GRANTED = "granted"
    DENIED = "denied"
    PROMPT = "prompt"


class PermissionManager:
    def __init__(self, require_confirmation: bool = True) -> None:
        self.require_confirmation = require_confirmation
        # capability -> PermissionState (in-memory; persisted via DB in production)
        self._decisions: dict[str, PermissionState] = {}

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

    def deny(self, capability: str) -> None:
        self._decisions[capability] = PermissionState.DENIED

    def needs_prompt(self, capability: str) -> bool:
        if capability not in CAPABILITIES:
            raise ValueError(f"Unknown capability: {capability}")
        return capability not in self._decisions

    def is_high_risk(self, capability: str) -> bool:
        return capability in HIGH_RISK

    def require_confirmation_for(self, capability: str) -> bool:
        return self.require_confirmation or self.is_high_risk(capability)


# Singleton permission manager
_perm_manager: PermissionManager | None = None


def get_permission_manager() -> PermissionManager:
    global _perm_manager
    if _perm_manager is None:
        _perm_manager = PermissionManager()
    return _perm_manager
