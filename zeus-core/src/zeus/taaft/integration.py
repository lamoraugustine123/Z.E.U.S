"""Provider Integration Manager — manages actual integrations via 3 methods."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from zeus.config import get_settings
from zeus.taaft.models import (
    DiscoveredTool,
    IntegrationMethod,
    IntegrationStatus,
    ProviderIntegration,
)

logger = logging.getLogger("zeus.taaft.integration")


class IntegrationError(Exception):
    pass


class AdapterNotFoundError(IntegrationError):
    pass


class ApprovalRequiredError(IntegrationError):
    pass


class PaidProviderError(IntegrationError):
    pass


@dataclass
class AdapterInfo:
    """Info about a ZEUS adapter that can integrate a provider."""
    name: str
    capability: str
    integration_method: IntegrationMethod
    config_schema: dict[str, Any] = None
    requires_approval: bool = True


# Registry of known ZEUS adapters and their capabilities
KNOWN_ADAPTERS: dict[str, AdapterInfo] = {
    "image_generation": AdapterInfo(
        name="image_generation",
        capability="IMAGE_GENERATION",
        integration_method=IntegrationMethod.OFFICIAL_API,
        config_schema={
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": ["pollinations", "huggingface", "comfyui", "browser"]},
                "api_key": {"type": "string"},
                "model": {"type": "string"},
            },
        },
        requires_approval=True,
    ),
    "code_assistant": AdapterInfo(
        name="code_assistant",
        capability="CODING",
        integration_method=IntegrationMethod.OFFICIAL_API,
        config_schema={
            "type": "object",
            "properties": {
                "provider": {"type": "string"},
                "api_key": {"type": "string"},
            },
        },
        requires_approval=True,
    ),
    "web_search": AdapterInfo(
        name="web_search",
        capability="RESEARCH",
        integration_method=IntegrationMethod.OFFICIAL_API,
        config_schema={
            "type": "object",
            "properties": {
                "provider": {"type": "string"},
                "api_key": {"type": "string"},
            },
        },
        requires_approval=True,
    ),
    "browser": AdapterInfo(
        name="browser",
        capability="WEB_AUTOMATION",
        integration_method=IntegrationMethod.BROWSER_AUTOMATION,
        config_schema={
            "type": "object",
            "properties": {
                "website": {"type": "string"},
                "selectors": {"type": "object"},
            },
        },
        requires_approval=True,
    ),
    "documents": AdapterInfo(
        name="documents",
        capability="DOCUMENT_GENERATION",
        integration_method=IntegrationMethod.OFFICIAL_API,
        config_schema={},
        requires_approval=True,
    ),
    "stt": AdapterInfo(
        name="stt",
        capability="SPEECH_TO_TEXT",
        integration_method=IntegrationMethod.OFFICIAL_API,
        config_schema={},
        requires_approval=True,
    ),
    "tts": AdapterInfo(
        name="tts",
        capability="TEXT_TO_SPEECH",
        integration_method=IntegrationMethod.OFFICIAL_API,
        config_schema={},
        requires_approval=True,
    ),
    "comfyui": AdapterInfo(
        name="comfyui",
        capability="IMAGE_GENERATION",
        integration_method=IntegrationMethod.LOCAL_PROVIDER,
        config_schema={
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "checkpoint": {"type": "string"},
            },
        },
        requires_approval=True,
    ),
}


class ProviderIntegrationManager:
    """Manages integration of discovered providers into ZEUS."""

    def __init__(self):
        self._settings = get_settings()
        self._adapters = KNOWN_ADAPTERS

    def find_adapter(self, capability: str, method: IntegrationMethod | None = None) -> AdapterInfo | None:
        """Find a ZEUS adapter for a capability and optional method."""
        for adapter in self._adapters.values():
            if adapter.capability == capability:
                if method is None or adapter.integration_method == method:
                    return adapter
        return None

    def list_adapters(self) -> list[AdapterInfo]:
        return list(self._adapters.values())

    def get_integration_method(self, tool: DiscoveredTool) -> IntegrationMethod | None:
        """Determine the best integration method for a tool."""
        # Check if tool has API available
        if tool.api_available is True:
            return IntegrationMethod.OFFICIAL_API
        # Check if automation is permitted
        if tool.automation_permitted is True:
            return IntegrationMethod.BROWSER_AUTOMATION
        # Check if it's a local provider we know
        if tool.slug in ("comfyui", "local"):
            return IntegrationMethod.LOCAL_PROVIDER
        return None

    def can_integrate(self, tool: DiscoveredTool) -> tuple[bool, str]:
        """Check if a tool can be integrated and return reason."""
        adapter = self.find_adapter(tool.capabilities[0] if tool.capabilities else "OTHER")
        if not adapter:
            return False, f"No ZEUS adapter for capability {tool.capabilities}"

        method = self.get_integration_method(tool)
        if method is None:
            return False, "No suitable integration method (no API, no automation permission)"

        if adapter.integration_method != method:
            return False, f"Adapter uses {adapter.integration_method.value}, tool needs {method.value}"

        if tool.pricing_tier in ("PAID", "FREE_TRIAL") and not tool.approved_for_paid:
            return False, "Paid provider requires explicit approval"

        return True, "Ready for integration"

    def create_integration(
        self,
        tool: DiscoveredTool,
        adapter_name: str,
        configuration: dict[str, Any] | None = None,
        auto_approve: bool = False,
    ) -> ProviderIntegration:
        """Create a new provider integration record."""
        adapter = self._adapters.get(adapter_name)
        if not adapter:
            raise AdapterNotFoundError(f"Unknown adapter: {adapter_name}")

        can, reason = self.can_integrate(tool)
        if not can:
            raise IntegrationError(f"Cannot integrate: {reason}")

        integration = ProviderIntegration(
            id=f"int-{tool.slug}-{adapter_name}",
            discovered_tool_id=tool.id,
            integration_method=adapter.integration_method,
            adapter_name=adapter_name,
            activation_status=IntegrationStatus.PENDING_APPROVAL if not auto_approve else IntegrationStatus.APPROVED,
            approval_status=IntegrationStatus.PENDING_APPROVAL if not auto_approve else IntegrationStatus.APPROVED,
            configuration=configuration or {},
        )

        if adapter.requires_approval and not auto_approve:
            raise ApprovalRequiredError(
                f"Integration requires user approval. "
                f"Adapter: {adapter_name}, Method: {adapter.integration_method.value}"
            )

        return integration

    def validate_configuration(self, adapter_name: str, config: dict[str, Any]) -> tuple[bool, list[str]]:
        """Validate integration configuration against adapter schema."""
        adapter = self._adapters.get(adapter_name)
        if not adapter or not adapter.config_schema:
            return True, []

        errors = []
        schema = adapter.config_schema
        required = schema.get("required", [])
        properties = schema.get("properties", {})

        for field_name in required:
            if field_name not in config:
                errors.append(f"Missing required field: {field_name}")

        for field_name, value in config.items():
            if field_name in properties:
                prop_schema = properties[field_name]
                expected_type = prop_schema.get("type")
                if expected_type == "string" and not isinstance(value, str):
                    errors.append(f"Field '{field_name}' must be a string")
                elif expected_type == "object" and not isinstance(value, dict):
                    errors.append(f"Field '{field_name}' must be an object")

        return len(errors) == 0, errors


_manager: ProviderIntegrationManager | None = None


def get_integration_manager() -> ProviderIntegrationManager:
    global _manager
    if _manager is None:
        _manager = ProviderIntegrationManager()
    return _manager
