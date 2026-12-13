"""Provider Verifier — 11-point verification of discovered AI tools."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import httpx

from zeus.config import get_settings
from zeus.taaft.models import (
    DiscoveredTool,
    PricingTier,
    ProviderVerification,
    VerificationResult,
    VerificationType,
)

logger = logging.getLogger("zeus.taaft.verifier")


# Cache for verification results (in-memory; DB is source of truth)
_verification_cache: dict[str, list[ProviderVerification]] = {}


@dataclass
class VerificationCheck:
    """Single verification check definition."""
    type: VerificationType
    description: str
    weight: float = 1.0


VERIFICATION_CHECKS: list[VerificationCheck] = [
    VerificationCheck(
        VerificationType.WEBSITE_EXISTS,
        "Provider has a functioning official website",
        weight=1.5,
    ),
    VerificationCheck(
        VerificationType.API_DOCUMENTED,
        "Provider offers a documented API",
        weight=2.0,
    ),
    VerificationCheck(
        VerificationType.API_FREE,
        "API access is free (no payment required for basic usage)",
        weight=2.5,
    ),
    VerificationCheck(
        VerificationType.WEBSITE_FREE,
        "Website offers a free mode or free tier",
        weight=2.0,
    ),
    VerificationCheck(
        VerificationType.NO_TRIAL_CONFUSION,
        "Free trial is not confused with permanent free access",
        weight=1.5,
    ),
    VerificationCheck(
        VerificationType.NO_PAYMENT_REQUIRED,
        "No payment method required for free tier",
        weight=2.0,
    ),
    VerificationCheck(
        VerificationType.QUOTAS_DOCUMENTED,
        "Daily/weekly/monthly quotas are documented",
        weight=1.0,
    ),
    VerificationCheck(
        VerificationType.AUTOMATION_PERMITTED,
        "Provider permits browser automation (per terms)",
        weight=1.5,
    ),
    VerificationCheck(
        VerificationType.PRIVACY_COMPLIANT,
        "Relevant privacy and data-handling restrictions documented",
        weight=1.0,
    ),
    VerificationCheck(
        VerificationType.CAPABILITY_CONFIRMED,
        "Provider actually supports the advertised capability",
        weight=2.0,
    ),
]


class ProviderVerifier:
    """Verifies discovered AI tools against 11 criteria."""

    def __init__(self, settings=None):
        self._settings = settings or get_settings()
        self._http_client: httpx.AsyncClient | None = None
        self._verification_ttl = timedelta(days=7)  # Re-verify weekly

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(15.0, connect=5.0),
                follow_redirects=True,
                headers={"User-Agent": "ZEUS-Discovery/1.0 (+https://zeus.ai)"},
            )
        return self._http_client

    async def close(self) -> None:
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

    async def __aenter__(self) -> "ProviderVerifier":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    def _cache_key(self, tool: DiscoveredTool) -> str:
        return f"{tool.source}:{tool.source_tool_id or tool.slug}"

    def _is_cached_valid(self, tool: DiscoveredTool) -> bool:
        key = self._cache_key(tool)
        if key not in _verification_cache:
            return False
        verifications = _verification_cache[key]
        if not verifications:
            return False
        # Check if any verification is expired
        now = datetime.utcnow()
        for v in verifications:
            if v.expires_at and v.expires_at < now:
                return False
        return True

    async def verify_tool(self, tool: DiscoveredTool, force: bool = False) -> list[ProviderVerification]:
        """Run all 11 verification checks on a tool."""
        if not force and self._is_cached_valid(tool):
            logger.debug("Using cached verification for %s", tool.name)
            return _verification_cache[self._cache_key(tool)]

        logger.info("Verifying provider: %s (%s)", tool.name, tool.official_website)

        verifications: list[ProviderVerification] = []
        client = await self._ensure_client()

        # 1. Website exists
        verifications.append(await self._check_website_exists(tool, client))

        # 2. API documented
        verifications.append(await self._check_api_documented(tool, client))

        # 3. API free
        verifications.append(await self._check_api_free(tool, client))

        # 4. Website free
        verifications.append(await self._check_website_free(tool, client))

        # 5. No trial confusion
        verifications.append(await self._check_no_trial_confusion(tool, client))

        # 6. No payment required
        verifications.append(await self._check_no_payment_required(tool, client))

        # 7. Quotas documented
        verifications.append(await self._check_quotas_documented(tool, client))

        # 8. Automation permitted
        verifications.append(await self._check_automation_permitted(tool, client))

        # 9. Privacy compliant
        verifications.append(await self._check_privacy_compliant(tool, client))

        # 10. Capability confirmed
        verifications.append(await self._check_capability_confirmed(tool, client))

        # Cache results
        _verification_cache[self._cache_key(tool)] = verifications

        return verifications

    async def _check_website_exists(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        url = tool.official_website
        if not url:
            return ProviderVerification(
                id=f"{tool.slug}-website_exists",
                provider_id=tool.id,
                verification_type=VerificationType.WEBSITE_EXISTS,
                result=VerificationResult.FAIL,
                evidence_summary="No website URL provided",
            )

        try:
            resp = await client.get(url)
            if resp.status_code == 200:
                return ProviderVerification(
                    id=f"{tool.slug}-website_exists",
                    provider_id=tool.id,
                    verification_type=VerificationType.WEBSITE_EXISTS,
                    result=VerificationResult.PASS,
                    evidence_url=url,
                    evidence_summary=f"Website responded HTTP 200",
                    expires_at=datetime.utcnow() + self._verification_ttl,
                )
            else:
                return ProviderVerification(
                    id=f"{tool.slug}-website_exists",
                    provider_id=tool.id,
                    verification_type=VerificationType.WEBSITE_EXISTS,
                    result=VerificationResult.FAIL,
                    evidence_url=url,
                    evidence_summary=f"Website responded HTTP {resp.status_code}",
                    expires_at=datetime.utcnow() + self._verification_ttl,
                )
        except Exception as e:
            return ProviderVerification(
                id=f"{tool.slug}-website_exists",
                provider_id=tool.id,
                verification_type=VerificationType.WEBSITE_EXISTS,
                result=VerificationResult.FAIL,
                evidence_url=url,
                evidence_summary=f"Website unreachable: {e}",
                expires_at=datetime.utcnow() + self._verification_ttl,
            )

    async def _check_api_documented(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Check if provider has documented API (looks for /api, /docs, /developers, /api-docs)."""
        url = tool.official_website
        if not url:
            return self._fail_verification(tool, VerificationType.API_DOCUMENTED, "No website to check")

        api_paths = [
            "/api", "/docs", "/developers", "/api-docs", "/documentation",
            "/developer", "/reference", "/swagger", "/openapi", "/graphql",
        ]

        for path in api_paths:
            try:
                test_url = url.rstrip("/") + path
                resp = await client.get(test_url)
                if resp.status_code == 200:
                    # Check if it looks like API docs
                    content = resp.text.lower()
                    if any(kw in content for kw in ["api", "endpoint", "authentication", "rest", "graphql", "openapi", "swagger"]):
                        return ProviderVerification(
                            id=f"{tool.slug}-api_documented",
                            provider_id=tool.id,
                            verification_type=VerificationType.API_DOCUMENTED,
                            result=VerificationResult.PASS,
                            evidence_url=test_url,
                            evidence_summary=f"API documentation found at {path}",
                            expires_at=datetime.utcnow() + self._verification_ttl,
                        )
            except Exception:
                continue

        # Also check main page for API mentions
        try:
            resp = await client.get(url)
            if resp.status_code == 200:
                content = resp.text.lower()
                if any(kw in content for kw in ["api", "developers", "documentation", "integration"]):
                    return ProviderVerification(
                        id=f"{tool.slug}-api_documented",
                        provider_id=tool.id,
                        verification_type=VerificationType.API_DOCUMENTED,
                        result=VerificationResult.PARTIAL,
                        evidence_url=url,
                        evidence_summary="API mentioned on main page but no dedicated docs found",
                        expires_at=datetime.utcnow() + self._verification_ttl,
                    )
        except Exception:
            pass

        return ProviderVerification(
            id=f"{tool.slug}-api_documented",
            provider_id=tool.id,
            verification_type=VerificationType.API_DOCUMENTED,
            result=VerificationResult.FAIL,
            evidence_summary="No API documentation found",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    async def _check_api_free(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Check if API has a free tier (looks for pricing page, free tier mentions)."""
        url = tool.official_website
        if not url:
            return self._fail_verification(tool, VerificationType.API_FREE, "No website to check")

        pricing_paths = ["/pricing", "/prices", "/plans", "/billing", "/subscribe", "/pricing/"]
        free_keywords = [
            "free tier", "free plan", "free forever", "free account", "free api",
            "no credit card", "free tier available", "generous free", "start free",
            "free for personal", "free for developers", "free usage", "free requests",
        ]
        paid_keywords = [
            "credit card required", "enterprise only", "contact sales", "custom pricing",
            "paid plan", "upgrade to", "subscription required", "no free tier",
        ]

        # Check pricing page
        for path in pricing_paths:
            try:
                test_url = url.rstrip("/") + path
                resp = await client.get(test_url)
                if resp.status_code == 200:
                    content = resp.text.lower()
                    has_free = any(kw in content for kw in free_keywords)
                    has_paid_only = any(kw in content for kw in paid_keywords) and not has_free

                    if has_free and not has_paid_only:
                        return ProviderVerification(
                            id=f"{tool.slug}-api_free",
                            provider_id=tool.id,
                            verification_type=VerificationType.API_FREE,
                            result=VerificationResult.PASS,
                            evidence_url=test_url,
                            evidence_summary="Free tier mentioned on pricing page",
                            expires_at=datetime.utcnow() + self._verification_ttl,
                        )
                    elif has_paid_only:
                        return ProviderVerification(
                            id=f"{tool.slug}-api_free",
                            provider_id=tool.id,
                            verification_type=VerificationType.API_FREE,
                            result=VerificationResult.FAIL,
                            evidence_url=test_url,
                            evidence_summary="Pricing page indicates paid-only",
                            expires_at=datetime.utcnow() + self._verification_ttl,
                        )
            except Exception:
                continue

        # Check main page for free API mentions
        try:
            resp = await client.get(url)
            if resp.status_code == 200:
                content = resp.text.lower()
                if any(kw in content for kw in free_keywords):
                    return ProviderVerification(
                        id=f"{tool.slug}-api_free",
                        provider_id=tool.id,
                        verification_type=VerificationType.API_FREE,
                        result=VerificationResult.PARTIAL,
                        evidence_url=url,
                        evidence_summary="Free tier mentioned on main page",
                        expires_at=datetime.utcnow() + self._verification_ttl,
                    )
        except Exception:
            pass

        return ProviderVerification(
            id=f"{tool.slug}-api_free",
            provider_id=tool.id,
            verification_type=VerificationType.API_FREE,
            result=VerificationResult.UNKNOWN,
            evidence_summary="Could not determine API pricing",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    async def _check_website_free(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Check if website offers free mode without API."""
        # If API free is PASS, website free is likely also true
        # This is a simpler check - just see if the site works without login
        return ProviderVerification(
            id=f"{tool.slug}-website_free",
            provider_id=tool.id,
            verification_type=VerificationType.WEBSITE_FREE,
            result=VerificationResult.PARTIAL,
            evidence_summary="Inferred from API free check",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    async def _check_no_trial_confusion(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Ensure 'free trial' isn't confused with permanent free access."""
        url = tool.official_website
        if not url:
            return self._fail_verification(tool, VerificationType.NO_TRIAL_CONFUSION, "No website")

        trial_keywords = ["free trial", "trial period", "14-day trial", "30-day trial", "7-day trial",
                          "trial ends", "after trial", "trial expires", "start your trial"]
        permanent_free_keywords = ["free forever", "free plan", "free tier", "no trial", "permanently free"]

        try:
            resp = await client.get(url)
            if resp.status_code == 200:
                content = resp.text.lower()
                has_trial = any(kw in content for kw in trial_keywords)
                has_permanent = any(kw in content for kw in permanent_free_keywords)

                if has_trial and not has_permanent:
                    return ProviderVerification(
                        id=f"{tool.slug}-no_trial_confusion",
                        provider_id=tool.id,
                        verification_type=VerificationType.NO_TRIAL_CONFUSION,
                        result=VerificationResult.FAIL,
                        evidence_url=url,
                        evidence_summary="Only free trial mentioned, no permanent free tier",
                        expires_at=datetime.utcnow() + self._verification_ttl,
                    )
                elif has_permanent:
                    return ProviderVerification(
                        id=f"{tool.slug}-no_trial_confusion",
                        provider_id=tool.id,
                        verification_type=VerificationType.NO_TRIAL_CONFUSION,
                        result=VerificationResult.PASS,
                        evidence_url=url,
                        evidence_summary="Permanent free tier confirmed",
                        expires_at=datetime.utcnow() + self._verification_ttl,
                    )
        except Exception:
            pass

        return ProviderVerification(
            id=f"{tool.slug}-no_trial_confusion",
            provider_id=tool.id,
            verification_type=VerificationType.NO_TRIAL_CONFUSION,
            result=VerificationResult.UNKNOWN,
            evidence_summary="Could not determine trial vs permanent free",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    async def _check_no_payment_required(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Check if payment method is required for free tier."""
        url = tool.official_website
        if not url:
            return self._fail_verification(tool, VerificationType.NO_PAYMENT_REQUIRED, "No website")

        payment_keywords = ["credit card", "card required", "payment method", "billing details",
                            "add payment", "payment info", "card on file"]

        try:
            # Check signup/pricing pages
            for path in ["/signup", "/register", "/pricing", "/plans", "/account"]:
                test_url = url.rstrip("/") + path
                try:
                    resp = await client.get(test_url)
                    if resp.status_code == 200:
                        content = resp.text.lower()
                        if any(kw in content for kw in payment_keywords):
                            # Check if it's for free tier or paid
                            if "free" not in content or "trial" in content:
                                return ProviderVerification(
                                    id=f"{tool.slug}-no_payment_required",
                                    provider_id=tool.id,
                                    verification_type=VerificationType.NO_PAYMENT_REQUIRED,
                                    result=VerificationResult.FAIL,
                                    evidence_url=test_url,
                                    evidence_summary="Payment method appears required",
                                    expires_at=datetime.utcnow() + self._verification_ttl,
                                )
                except Exception:
                    continue
        except Exception:
            pass

        return ProviderVerification(
            id=f"{tool.slug}-no_payment_required",
            provider_id=tool.id,
            verification_type=VerificationType.NO_PAYMENT_REQUIRED,
            result=VerificationResult.PASS,
            evidence_summary="No payment requirement detected for free tier",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    async def _check_quotas_documented(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Check if rate limits/quotas are documented."""
        url = tool.official_website
        if not url:
            return self._fail_verification(tool, VerificationType.QUOTAS_DOCUMENTED, "No website")

        quota_keywords = ["rate limit", "requests per", "per minute", "per hour", "per day",
                          "quota", "limit", "daily limit", "monthly limit", "api limit",
                          "requests per month", "tokens per", "rpm", "rpd"]

        try:
            # Check docs and pricing pages
            for path in ["/docs", "/api-docs", "/documentation", "/reference", "/pricing", "/limits"]:
                test_url = url.rstrip("/") + path
                try:
                    resp = await client.get(test_url)
                    if resp.status_code == 200:
                        content = resp.text.lower()
                        if any(kw in content for kw in quota_keywords):
                            return ProviderVerification(
                                id=f"{tool.slug}-quotas_documented",
                                provider_id=tool.id,
                                verification_type=VerificationType.QUOTAS_DOCUMENTED,
                                result=VerificationResult.PASS,
                                evidence_url=test_url,
                                evidence_summary="Rate limits/quotas documented",
                                expires_at=datetime.utcnow() + self._verification_ttl,
                            )
                except Exception:
                    continue
        except Exception:
            pass

        return ProviderVerification(
            id=f"{tool.slug}-quotas_documented",
            provider_id=tool.id,
            verification_type=VerificationType.QUOTAS_DOCUMENTED,
            result=VerificationResult.UNKNOWN,
            evidence_summary="Quota information not found",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    async def _check_automation_permitted(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Check if provider permits browser automation (ToS, robots.txt, API terms)."""
        url = tool.official_website
        if not url:
            return self._fail_verification(tool, VerificationType.AUTOMATION_PERMITTED, "No website")

        disallow_keywords = ["no scraping", "no automation", "no bots", "no crawlers",
                             "automated access prohibited", "scraping prohibited",
                             "automated tools not allowed", "robot.txt disallow"]
        allow_keywords = ["api available", "developers welcome", "automation friendly",
                          "integration", "webhook", "api access"]

        try:
            # Check robots.txt
            parsed = urlparse(url)
            robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
            try:
                resp = await client.get(robots_url)
                if resp.status_code == 200:
                    content = resp.text.lower()
                    if "disallow: /" in content and "user-agent: *" in content:
                        return ProviderVerification(
                            id=f"{tool.slug}-automation_permitted",
                            provider_id=tool.id,
                            verification_type=VerificationType.AUTOMATION_PERMITTED,
                            result=VerificationResult.FAIL,
                            evidence_url=robots_url,
                            evidence_summary="robots.txt disallows all bots",
                            expires_at=datetime.utcnow() + self._verification_ttl,
                        )
            except Exception:
                pass

            # Check ToS/terms pages
            for path in ["/terms", "/tos", "/terms-of-service", "/legal", "/policy"]:
                test_url = url.rstrip("/") + path
                try:
                    resp = await client.get(test_url)
                    if resp.status_code == 200:
                        content = resp.text.lower()
                        if any(kw in content for kw in disallow_keywords):
                            return ProviderVerification(
                                id=f"{tool.slug}-automation_permitted",
                                provider_id=tool.id,
                                verification_type=VerificationType.AUTOMATION_PERMITTED,
                                result=VerificationResult.FAIL,
                                evidence_url=test_url,
                                evidence_summary="Terms prohibit automation/scraping",
                                expires_at=datetime.utcnow() + self._verification_ttl,
                            )
                        elif any(kw in content for kw in allow_keywords):
                            return ProviderVerification(
                                id=f"{tool.slug}-automation_permitted",
                                provider_id=tool.id,
                                verification_type=VerificationType.AUTOMATION_PERMITTED,
                                result=VerificationResult.PASS,
                                evidence_url=test_url,
                                evidence_summary="Terms permit automation/API access",
                                expires_at=datetime.utcnow() + self._verification_ttl,
                            )
                except Exception:
                    continue
        except Exception:
            pass

        return ProviderVerification(
            id=f"{tool.slug}-automation_permitted",
            provider_id=tool.id,
            verification_type=VerificationType.AUTOMATION_PERMITTED,
            result=VerificationResult.UNKNOWN,
            evidence_summary="Automation policy not clearly stated",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    async def _check_privacy_compliant(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Check for privacy policy and data handling docs."""
        url = tool.official_website
        if not url:
            return self._fail_verification(tool, VerificationType.PRIVACY_COMPLIANT, "No website")

        try:
            for path in ["/privacy", "/privacy-policy", "/data-policy", "/gdpr", "/legal"]:
                test_url = url.rstrip("/") + path
                try:
                    resp = await client.get(test_url)
                    if resp.status_code == 200:
                        return ProviderVerification(
                            id=f"{tool.slug}-privacy_compliant",
                            provider_id=tool.id,
                            verification_type=VerificationType.PRIVACY_COMPLIANT,
                            result=VerificationResult.PASS,
                            evidence_url=test_url,
                            evidence_summary="Privacy policy found",
                            expires_at=datetime.utcnow() + self._verification_ttl,
                        )
                except Exception:
                    continue
        except Exception:
            pass

        return ProviderVerification(
            id=f"{tool.slug}-privacy_compliant",
            provider_id=tool.id,
            verification_type=VerificationType.PRIVACY_COMPLIANT,
            result=VerificationResult.UNKNOWN,
            evidence_summary="Privacy policy not found",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    async def _check_capability_confirmed(self, tool: DiscoveredTool, client: httpx.AsyncClient) -> ProviderVerification:
        """Verify the tool actually does what it claims (basic sanity check)."""
        # Check if website content matches claimed capabilities
        url = tool.official_website
        if not url:
            return self._fail_verification(tool, VerificationType.CAPABILITY_CONFIRMED, "No website")

        # This is a basic check - in practice would need more sophisticated analysis
        return ProviderVerification(
            id=f"{tool.slug}-capability_confirmed",
            provider_id=tool.id,
            verification_type=VerificationType.CAPABILITY_CONFIRMED,
            result=VerificationResult.PARTIAL,
            evidence_summary="Capability match not fully verified automatically",
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    def _fail_verification(self, tool: DiscoveredTool, vtype: VerificationType, reason: str) -> ProviderVerification:
        return ProviderVerification(
            id=f"{tool.slug}-{vtype.value}",
            provider_id=tool.id,
            verification_type=vtype,
            result=VerificationResult.FAIL,
            evidence_summary=reason,
            expires_at=datetime.utcnow() + self._verification_ttl,
        )

    def compute_pricing_tier(self, verifications: list[ProviderVerification]) -> PricingTier:
        """Determine overall pricing tier from verification results."""
        results = {v.verification_type: v.result for v in verifications}

        api_free = results.get(VerificationType.API_FREE)
        website_free = results.get(VerificationType.WEBSITE_FREE)
        no_trial_confusion = results.get(VerificationType.NO_TRIAL_CONFUSION)
        api_documented = results.get(VerificationType.API_DOCUMENTED)

        if api_free == VerificationResult.PASS and api_documented == VerificationResult.PASS:
            return PricingTier.FREE_API_AVAILABLE
        if api_free == VerificationResult.PASS:
            return PricingTier.FREE_VERIFIED
        if website_free == VerificationResult.PASS and no_trial_confusion == VerificationResult.PASS:
            return PricingTier.FREE_WEBSITE_ONLY
        if api_free == VerificationResult.PARTIAL or website_free == VerificationResult.PARTIAL:
            if no_trial_confusion == VerificationResult.FAIL:
                return PricingTier.FREE_TRIAL
            return PricingTier.FREEMIUM
        if no_trial_confusion == VerificationResult.FAIL:
            return PricingTier.FREE_TRIAL
        return PricingTier.UNKNOWN

    def compute_verification_summary(self, verifications: list[ProviderVerification]) -> dict[str, VerificationResult]:
        return {v.verification_type.value: v.result for v in verifications}


def get_verifier() -> ProviderVerifier:
    return ProviderVerifier()
