"""Pydantic models for TAAFT/ReefAPI responses and internal discovery types."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class PricingTier(str, Enum):
    """Normalized pricing classification."""
    FREE_VERIFIED = "FREE_VERIFIED"      # Verified permanently free
    FREE_API_AVAILABLE = "FREE_API_AVAILABLE"  # Free API access confirmed
    FREE_WEBSITE_ONLY = "FREE_WEBSITE_ONLY"    # Free only via website
    FREEMIUM = "FREEMIUM"                # Free tier + paid upgrades
    FREE_TRIAL = "FREE_TRIAL"            # Limited-time free trial
    PAID = "PAID"                        # No free access
    UNKNOWN = "UNKNOWN"                  # Cannot determine
    UNVERIFIED = "UNVERIFIED"            # Not yet verified
    UNAVAILABLE = "UNAVAILABLE"          # Provider offline/gone


class VerificationType(str, Enum):
    WEBSITE_EXISTS = "website_exists"
    API_DOCUMENTED = "api_documented"
    API_FREE = "api_free"
    WEBSITE_FREE = "website_free"
    NO_TRIAL_CONFUSION = "no_trial_confusion"
    NO_PAYMENT_REQUIRED = "no_payment_required"
    QUOTAS_DOCUMENTED = "quotas_documented"
    AUTOMATION_PERMITTED = "automation_permitted"
    PRIVACY_COMPLIANT = "privacy_compliant"
    CAPABILITY_CONFIRMED = "capability_confirmed"


class VerificationResult(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    PARTIAL = "partial"
    UNKNOWN = "unknown"


class CapabilityCategory(str, Enum):
    IMAGE_GENERATION = "IMAGE_GENERATION"
    IMAGE_EDITING = "IMAGE_EDITING"
    VIDEO_GENERATION = "VIDEO_GENERATION"
    VIDEO_EDITING = "VIDEO_EDITING"
    CODING = "CODING"
    RESEARCH = "RESEARCH"
    CHAT = "CHAT"
    REASONING = "REASONING"
    SPEECH_TO_TEXT = "SPEECH_TO_TEXT"
    TEXT_TO_SPEECH = "TEXT_TO_SPEECH"
    AUDIO_GENERATION = "AUDIO_GENERATION"
    MUSIC_GENERATION = "MUSIC_GENERATION"
    DOCUMENT_PROCESSING = "DOCUMENT_PROCESSING"
    DOCUMENT_GENERATION = "DOCUMENT_GENERATION"
    PRESENTATION_GENERATION = "PRESENTATION_GENERATION"
    SPREADSHEET_GENERATION = "SPREADSHEET_GENERATION"
    DATA_ANALYSIS = "DATA_ANALYSIS"
    WEB_AUTOMATION = "WEB_AUTOMATION"
    BROWSER_AUTOMATION = "BROWSER_AUTOMATION"
    WORKFLOW_AUTOMATION = "WORKFLOW_AUTOMATION"
    EDUCATION = "EDUCATION"
    TRANSLATION = "TRANSLATION"
    BUSINESS = "BUSINESS"
    OTHER = "OTHER"


class IntegrationMethod(str, Enum):
    OFFICIAL_API = "official_api"
    BROWSER_AUTOMATION = "browser_automation"
    LOCAL_PROVIDER = "local_provider"
    NOT_INTEGRABLE = "not_integrable"


class IntegrationStatus(str, Enum):
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    ACTIVE = "active"
    DISABLED = "disabled"
    FAILED = "failed"


@dataclass
class DiscoveredTool:
    """Internal representation of a discovered AI tool."""
    id: str
    source: str = "taaft"
    source_tool_id: str = ""
    slug: str = ""
    name: str = ""
    description: str = ""
    official_website: str = ""
    categories: list[str] = field(default_factory=list)
    tasks: list[str] = field(default_factory=list)
    capabilities: list[CapabilityCategory] = field(default_factory=list)
    directory_pricing_model: str = ""
    directory_starting_price: float | None = None
    directory_currency: str = "USD"
    pricing_tier: PricingTier = PricingTier.UNVERIFIED
    discovery_date: datetime = field(default_factory=datetime.utcnow)
    last_seen_at: datetime = field(default_factory=datetime.utcnow)
    raw_metadata: dict[str, Any] = field(default_factory=dict)
    status: str = "discovered"
    verification_status: dict[str, VerificationResult] = field(default_factory=dict)
    verification_evidence: dict[str, str] = field(default_factory=dict)
    last_verified_at: datetime | None = None
    next_verification_due: datetime | None = None


@dataclass
class ProviderVerification:
    """Record of a provider verification check."""
    id: str
    provider_id: str
    verification_type: VerificationType
    result: VerificationResult
    evidence_url: str = ""
    evidence_summary: str = ""
    checked_at: datetime = field(default_factory=datetime.utcnow)
    expires_at: datetime | None = None
    checker: str = "automated"


@dataclass
class ProviderIntegration:
    """Link between discovered tool and ZEUS integration."""
    id: str
    discovered_tool_id: str
    integration_method: IntegrationMethod
    adapter_name: str = ""
    activation_status: IntegrationStatus = IntegrationStatus.PENDING_APPROVAL
    approval_status: IntegrationStatus = IntegrationStatus.PENDING_APPROVAL
    configuration: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    approved_by: str | None = None
    approved_at: datetime | None = None


@dataclass
class DiscoveryHistory:
    """Log of discovery operations."""
    id: str
    query: str
    category: str | None = None
    results_count: int = 0
    source: str = "taaft"
    credits_consumed: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)
    error: str | None = None


# --- Search/Discovery DTOs ---

class DiscoveryQuery(BaseModel):
    """Natural language discovery request."""
    query: str = Field(..., min_length=1, max_length=500)
    category_hint: str | None = None
    capability_hint: list[CapabilityCategory] | None = None
    free_only: bool = True
    max_results: int = Field(20, ge=1, le=100)


class DiscoveryResult(BaseModel):
    """Single discovery result for UI."""
    tool: "DiscoveredToolDTO"
    match_reason: str = ""
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    pricing_tier: PricingTier
    verification_summary: dict[str, VerificationResult] = Field(default_factory=dict)
    integration_ready: bool = False


class DiscoveredToolDTO(BaseModel):
    """Serializable discovered tool."""
    id: str
    slug: str
    name: str
    description: str
    official_website: str
    categories: list[str]
    tasks: list[str]
    capabilities: list[str]
    directory_pricing_model: str
    directory_starting_price: float | None
    directory_currency: str
    pricing_tier: str
    is_free: bool | None
    free_tier: bool | None
    api_available: bool | None
    registration_required: bool | None
    payment_required: bool | None
    logo_url: str
    maker: str | None
    country: str
    released_at: str | None
    saves: int
    discovery_date: datetime
    last_verified_at: datetime | None
    verification_status: dict[str, str] = Field(default_factory=dict)


class CategoryDTO(BaseModel):
    """TAAFT category for browsing."""
    id: str
    name: str
    slug: str
    description: str = ""
    tool_count: int = 0
    icon: str = ""


class CreditsDTO(BaseModel):
    """ReefAPI credit info for UI."""
    remaining: int | None
    total: int | None
    last_checked: float | None
    estimated_consumed_this_session: int = 0


class DiscoveryStatsDTO(BaseModel):
    """Dashboard stats."""
    total_discovered: int = 0
    verified_free: int = 0
    free_api_available: int = 0
    browser_only: int = 0
    paid: int = 0
    active_integrations: int = 0
    needs_reverification: int = 0
    last_discovery: datetime | None = None
    credits: CreditsDTO | None = None


# Forward reference resolution
DiscoveryResult.model_rebuild()
