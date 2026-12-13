"""Tests for Provider Verifier."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from zeus.taaft.models import (
    DiscoveredTool,
    ProviderVerification,
    VerificationResult,
    VerificationType,
)
from zeus.taaft.verifier import ProviderVerifier


class MockHTTPClient:
    def __init__(self, responses: dict[str, tuple[int, str]] | None = None):
        self._responses = responses or {}

    async def get(self, url: str, **kwargs):
        if url in self._responses:
            status, text = self._responses[url]
        else:
            # Default responses
            if "robots.txt" in url:
                status, text = 200, "User-agent: *\nAllow: /"
            elif "/pricing" in url or "/plans" in url:
                status, text = 200, "Free tier available. No credit card required."
            elif "/docs" in url or "/api" in url:
                status, text = 200, "API Documentation. REST endpoints available."
            elif "/terms" in url or "/tos" in url:
                status, text = 200, "Terms of service. Automation permitted via API."
            elif "/privacy" in url:
                status, text = 200, "Privacy Policy. We protect your data."
            else:
                status, text = 200, "<html>Welcome to Example</html>"
        response = MagicMock()
        response.status_code = status
        response.text = text
        return response


@pytest.fixture
def sample_tool():
    return DiscoveredTool(
        id="tool-123",
        slug="test-tool",
        name="Test Tool",
        description="A test AI tool",
        official_website="https://example.com",
        categories=["image-generation"],
        tasks=["generate"],
    )


@pytest.fixture
def verifier():
    return ProviderVerifier()


class TestProviderVerifier:
    @pytest.mark.asyncio
    async def test_verify_tool_website_exists_pass(self, verifier, sample_tool):
        client = MockHTTPClient()
        verifications = await verifier.verify_tool(sample_tool, force=True)

        website_check = next(v for v in verifications if v.verification_type == VerificationType.WEBSITE_EXISTS)
        assert website_check.result == VerificationResult.PASS
        assert website_check.evidence_url == "https://example.com"

    @pytest.mark.asyncio
    async def test_verify_tool_website_exists_fail(self, verifier):
        tool = DiscoveredTool(
            id="tool-456",
            slug="bad-tool",
            name="Bad Tool",
            official_website="https://nonexistent.example.com",
        )

        client = MockHTTPClient({
            "https://nonexistent.example.com": (404, "Not Found"),
        })

        with patch.object(verifier, "_ensure_client", new_callable=AsyncMock) as mock_client:
            mock_client.return_value = client
            verifications = await verifier.verify_tool(tool, force=True)

        website_check = next(v for v in verifications if v.verification_type == VerificationType.WEBSITE_EXISTS)
        assert website_check.result == VerificationResult.FAIL

    @pytest.mark.asyncio
    async def test_verify_tool_api_documented_pass(self, verifier, sample_tool):
        client = MockHTTPClient({
            "https://example.com/docs": (200, "API Documentation. REST endpoints available. Authentication required."),
        })

        with patch.object(verifier, "_ensure_client", new_callable=AsyncMock) as mock_client:
            mock_client.return_value = client
            verifications = await verifier.verify_tool(sample_tool, force=True)

        api_check = next(v for v in verifications if v.verification_type == VerificationType.API_DOCUMENTED)
        assert api_check.result == VerificationResult.PASS

    @pytest.mark.asyncio
    async def test_verify_tool_api_free_pass(self, verifier, sample_tool):
        client = MockHTTPClient({
            "https://example.com/pricing": (200, "Free tier available. No credit card required. Free plan forever."),
        })

        with patch.object(verifier, "_ensure_client", new_callable=AsyncMock) as mock_client:
            mock_client.return_value = client
            verifications = await verifier.verify_tool(sample_tool, force=True)

        free_check = next(v for v in verifications if v.verification_type == VerificationType.API_FREE)
        assert free_check.result == VerificationResult.PASS

    @pytest.mark.asyncio
    async def test_verify_tool_no_trial_confusion_pass(self, verifier, sample_tool):
        client = MockHTTPClient({
            "https://example.com": (200, "Free plan forever. No trial. Permanently free."),
        })

        with patch.object(verifier, "_ensure_client", new_callable=AsyncMock) as mock_client:
            mock_client.return_value = client
            verifications = await verifier.verify_tool(sample_tool, force=True)

        trial_check = next(v for v in verifications if v.verification_type == VerificationType.NO_TRIAL_CONFUSION)
        assert trial_check.result == VerificationResult.PASS

    @pytest.mark.asyncio
    async def test_verify_tool_no_trial_confusion_fail(self, verifier):
        tool = DiscoveredTool(
            id="tool-789",
            slug="trial-tool",
            name="Trial Tool",
            official_website="https://trial.example.com",
        )

        client = MockHTTPClient({
            "https://trial.example.com": (200, "Start your 14-day free trial. After trial, subscription required."),
        })

        with patch.object(verifier, "_ensure_client", new_callable=AsyncMock) as mock_client:
            mock_client.return_value = client
            verifications = await verifier.verify_tool(tool, force=True)

        trial_check = next(v for v in verifications if v.verification_type == VerificationType.NO_TRIAL_CONFUSION)
        assert trial_check.result == VerificationResult.FAIL

    @pytest.mark.asyncio
    async def test_verify_tool_automation_permitted_pass(self, verifier, sample_tool):
        client = MockHTTPClient({
            "https://example.com/robots.txt": (200, "User-agent: *\nAllow: /"),
            "https://example.com/terms": (200, "API access permitted. Automation welcome."),
        })

        with patch.object(verifier, "_ensure_client", new_callable=AsyncMock) as mock_client:
            mock_client.return_value = client
            verifications = await verifier.verify_tool(sample_tool, force=True)

        auto_check = next(v for v in verifications if v.verification_type == VerificationType.AUTOMATION_PERMITTED)
        assert auto_check.result == VerificationResult.PASS

    @pytest.mark.asyncio
    async def test_verify_tool_automation_permitted_fail_robots(self, verifier):
        tool = DiscoveredTool(
            id="tool-blocked",
            slug="blocked-tool",
            name="Blocked Tool",
            official_website="https://blocked.example.com",
        )

        client = MockHTTPClient({
            "https://blocked.example.com/robots.txt": (200, "User-agent: *\nDisallow: /"),
        })

        with patch.object(verifier, "_ensure_client", new_callable=AsyncMock) as mock_client:
            mock_client.return_value = client
            verifications = await verifier.verify_tool(tool, force=True)

        auto_check = next(v for v in verifications if v.verification_type == VerificationType.AUTOMATION_PERMITTED)
        assert auto_check.result == VerificationResult.FAIL

    @pytest.mark.asyncio
    async def test_compute_pricing_tier_free_api(self, verifier):
        verifications = [
            ProviderVerification(
                id="1", provider_id="test", verification_type=VerificationType.API_FREE,
                result=VerificationResult.PASS,
            ),
            ProviderVerification(
                id="2", provider_id="test", verification_type=VerificationType.API_DOCUMENTED,
                result=VerificationResult.PASS,
            ),
            ProviderVerification(
                id="3", provider_id="test", verification_type=VerificationType.NO_TRIAL_CONFUSION,
                result=VerificationResult.PASS,
            ),
        ]
        tier = verifier.compute_pricing_tier(verifications)
        assert tier.value == "FREE_API_AVAILABLE"

    @pytest.mark.asyncio
    async def test_compute_pricing_tier_free_trial(self, verifier):
        verifications = [
            ProviderVerification(
                id="1", provider_id="test", verification_type=VerificationType.API_FREE,
                result=VerificationResult.PARTIAL,
            ),
            ProviderVerification(
                id="2", provider_id="test", verification_type=VerificationType.NO_TRIAL_CONFUSION,
                result=VerificationResult.FAIL,
            ),
        ]
        tier = verifier.compute_pricing_tier(verifications)
        assert tier.value == "FREE_TRIAL"

    @pytest.mark.asyncio
    async def test_compute_pricing_tier_unknown(self, verifier):
        verifications = [
            ProviderVerification(
                id="1", provider_id="test", verification_type=VerificationType.API_FREE,
                result=VerificationResult.UNKNOWN,
            ),
        ]
        tier = verifier.compute_pricing_tier(verifications)
        assert tier.value == "UNKNOWN"

    @pytest.mark.asyncio
    async def test_verify_tool_caching(self, verifier, sample_tool):
        client = MockHTTPClient()
        # First call
        v1 = await verifier.verify_tool(sample_tool, force=True)
        # Second call should use cache
        v2 = await verifier.verify_tool(sample_tool, force=False)

        assert v1 == v2  # Same cached results


class TestVerificationResult:
    def test_verification_result_enum(self):
        assert VerificationResult.PASS.value == "pass"
        assert VerificationResult.FAIL.value == "fail"
        assert VerificationResult.PARTIAL.value == "partial"
        assert VerificationResult.UNKNOWN.value == "unknown"


class TestVerificationType:
    def test_verification_type_enum(self):
        assert VerificationType.WEBSITE_EXISTS.value == "website_exists"
        assert VerificationType.API_FREE.value == "api_free"
        assert VerificationType.NO_TRIAL_CONFUSION.value == "no_trial_confusion"
        assert VerificationType.AUTOMATION_PERMITTED.value == "automation_permitted"
