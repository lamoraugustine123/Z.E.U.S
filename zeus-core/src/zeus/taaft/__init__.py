"""TAAFT Discovery Module — Universal AI Tool Discovery & Integration."""

from zeus.taaft.client import ReefAPIClient, get_reef_client, close_reef_client
from zeus.taaft.discovery import UniversalDiscoveryEngine
from zeus.taaft.verifier import ProviderVerifier, get_verifier
from zeus.taaft.capability import CapabilityRegistry, get_capability_registry, CapabilityCategory
from zeus.taaft.integration import ProviderIntegrationManager, get_integration_manager
from zeus.taaft.monitor import ProviderMonitor, get_provider_monitor, close_provider_monitor
from zeus.taaft.models import (
    PricingTier,
    VerificationType,
    VerificationResult,
    CapabilityCategory,
    IntegrationMethod,
    IntegrationStatus,
    DiscoveredTool,
    ProviderVerification,
    ProviderIntegration,
    DiscoveryHistory,
    DiscoveryQuery,
    DiscoveryResult,
    DiscoveredToolDTO,
    CategoryDTO,
    CreditsDTO,
    DiscoveryStatsDTO,
)

__all__ = [
    # Client
    "ReefAPIClient",
    "get_reef_client",
    "close_reef_client",
    # Discovery
    "UniversalDiscoveryEngine",
    # Verification
    "ProviderVerifier",
    "get_verifier",
    # Capability
    "CapabilityRegistry",
    "get_capability_registry",
    "CapabilityCategory",
    # Integration
    "ProviderIntegrationManager",
    "get_integration_manager",
    # Monitor
    "ProviderMonitor",
    "get_provider_monitor",
    "close_provider_monitor",
    # Models
    "PricingTier",
    "VerificationType",
    "VerificationResult",
    "CapabilityCategory",
    "IntegrationMethod",
    "IntegrationStatus",
    "DiscoveredTool",
    "ProviderVerification",
    "ProviderIntegration",
    "DiscoveryHistory",
    "DiscoveryQuery",
    "DiscoveryResult",
    "DiscoveredToolDTO",
    "CategoryDTO",
    "CreditsDTO",
    "DiscoveryStatsDTO",
]
