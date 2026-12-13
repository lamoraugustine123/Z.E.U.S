"""AI Tool Discovery REST API (spec §6–§7).

Endpoints for the AI TOOL DISCOVERY frontend section.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from zeus.config import get_settings
from zeus.taaft import (
    CapabilityCategory,
    CreditsDTO,
    DiscoveryQuery,
    DiscoveryResult,
    DiscoveryStatsDTO,
    DiscoveredToolDTO,
    get_capability_registry,
    get_integration_manager,
    get_provider_monitor,
    get_reef_client,
    get_verifier,
)

router = APIRouter(prefix="/api/v1/discovery", tags=["discovery"])
logger = logging.getLogger("zeus.api.discovery")


# --- Request/Response models ---

class SearchRequest(BaseModel):
    query: str
    category_hint: str | None = None
    capability_hint: list[str] | None = None
    free_only: bool = True
    max_results: int = 20


class SearchResponse(BaseModel):
    results: list[DiscoveryResult]
    credits_used: int
    has_more: bool = False


class VerifyRequest(BaseModel):
    tool_id: str
    force: bool = False


class VerifyResponse(BaseModel):
    tool_id: str
    pricing_tier: str
    verifications: dict[str, str]
    summary: str


class IntegrateRequest(BaseModel):
    tool_id: str
    adapter_name: str
    configuration: dict[str, Any] | None = None
    auto_approve: bool = False


class IntegrateResponse(BaseModel):
    integration_id: str
    status: str
    requires_approval: bool


class MonitorConfigRequest(BaseModel):
    enabled: bool | None = None
    reverify_interval_days: int | None = None
    new_tools_interval_hours: int | None = None
    max_credits_per_run: int | None = None
    pause_on_credit_low: int | None = None


# --- Endpoints ---

@router.get("", tags=["discovery"])
async def discovery_root() -> dict[str, Any]:
    return {
        "service": "zeus-discovery",
        "endpoints": [
            "search", "categories", "verify", "integrate",
            "stats", "credits", "monitor/config", "monitor/status",
        ],
    }


@router.post("/search", response_model=SearchResponse, tags=["discovery"])
async def search_tools(request: SearchRequest) -> SearchResponse:
    """Natural-language search for AI tools via TAAFT."""
    client = get_reef_client()
    if not client.is_configured:
        raise HTTPException(status_code=503, detail="ReefAPI not configured (set ZEUS_REEF_API_KEY)")

    from zeus.taaft.discovery import UniversalDiscoveryEngine
    from zeus.taaft.capability import CapabilityCategory

    capability_hints = None
    if request.capability_hint:
        capability_hints = [CapabilityCategory(c) for c in request.capability_hint]

    query = DiscoveryQuery(
        query=request.query,
        category_hint=request.category_hint,
        capability_hint=capability_hints,
        free_only=request.free_only,
        max_results=request.max_results,
    )

    engine = UniversalDiscoveryEngine(client)
    results = await engine.discover(query)

    credits_used = client.get_stats()["estimated_credits_consumed"]

    return SearchResponse(
        results=results,
        credits_used=credits_used,
        has_more=len(results) >= request.max_results,
    )


@router.get("/categories", tags=["discovery"])
async def list_categories() -> list[dict[str, Any]]:
    """Get all capability categories with TAAFT mappings."""
    registry = get_capability_registry()
    categories = []
    for cat in registry.all_categories():
        info = registry.get_info(cat)
        categories.append({
            "id": cat.value,
            "label": info.label,
            "icon": info.icon,
            "description": info.description,
            "taaft_keywords": info.taaft_keywords,
            "zeus_adapter": info.zeus_adapter,
        })
    return categories


@router.post("/verify", response_model=VerifyResponse, tags=["discovery"])
async def verify_tool(request: VerifyRequest) -> VerifyResponse:
    """Run 11-point verification on a discovered tool."""
    # In a real implementation, this would fetch the tool from DB by ID
    # For now, return a placeholder
    raise HTTPException(status_code=501, detail="Verification requires tool lookup from DB")


@router.post("/integrate", response_model=IntegrateResponse, tags=["discovery"])
async def integrate_tool(request: IntegrateRequest) -> IntegrateResponse:
    """Request integration of a discovered tool."""
    manager = get_integration_manager()
    # In a real implementation, fetch tool from DB and create integration
    raise HTTPException(status_code=501, detail="Integration requires tool lookup from DB")


@router.get("/stats", response_model=DiscoveryStatsDTO, tags=["discovery"])
async def get_discovery_stats() -> DiscoveryStatsDTO:
    """Get discovery dashboard statistics."""
    client = get_reef_client()
    credits_info = await client.check_credits()

    return DiscoveryStatsDTO(
        total_discovered=0,
        verified_free=0,
        free_api_available=0,
        browser_only=0,
        paid=0,
        active_integrations=0,
        needs_reverification=0,
        last_discovery=None,
        credits=CreditsDTO(
            remaining=credits_info.remaining,
            total=credits_info.total,
            last_checked=credits_info.last_checked,
            estimated_consumed_this_session=client.get_stats()["estimated_credits_consumed"],
        ),
    )


@router.get("/credits", response_model=CreditsDTO, tags=["discovery"])
async def get_credits() -> CreditsDTO:
    """Get ReefAPI credit status."""
    client = get_reef_client()
    credits_info = await client.check_credits()
    return CreditsDTO(
        remaining=credits_info.remaining,
        total=credits_info.total,
        last_checked=credits_info.last_checked,
        estimated_consumed_this_session=client.get_stats()["estimated_credits_consumed"],
    )


@router.get("/monitor/status", tags=["discovery"])
async def get_monitor_status() -> dict[str, Any]:
    """Get provider monitor status."""
    monitor = get_provider_monitor()
    return {
        "running": monitor.is_running,
        "config": {
            "enabled": monitor.get_config().enabled,
            "reverify_interval_days": monitor.get_config().reverify_interval_days,
            "new_tools_interval_hours": monitor.get_config().new_tools_interval_hours,
            "max_credits_per_run": monitor.get_config().max_credits_per_run,
            "pause_on_credit_low": monitor.get_config().pause_on_credit_low,
        },
        "stats": monitor.get_stats().__dict__,
    }


@router.post("/monitor/config", tags=["discovery"])
async def update_monitor_config(request: MonitorConfigRequest) -> dict[str, Any]:
    """Update provider monitor configuration."""
    monitor = get_provider_monitor()
    config = monitor.update_config(**request.model_dump(exclude_none=True))
    return {"config": config.__dict__}
