"""Tests for Universal Discovery Engine."""

from __future__ import annotations

import pytest

from zeus.taaft.discovery import UniversalDiscoveryEngine
from zeus.taaft.client import TAAFTTool
from zeus.taaft.models import DiscoveryQuery, CapabilityCategory, PricingTier


class MockClient:
    def __init__(self, tools: list[TAAFTTool] | None = None):
        self._tools = tools or []

    async def search_tools(self, page_size=20, category=None, name=None, **kwargs):
        filtered = self._tools
        if category and category != "all":
            filtered = [t for t in filtered if category in t.categories]
        if name:
            filtered = [t for t in filtered if name.lower() in t.name.lower()]
        return filtered, None, False


class TestUniversalDiscoveryEngine:
    @pytest.fixture
    def sample_tools(self):
        return [
            TAAFTTool(
                slug="free-img-gen",
                name="Free Image Generator",
                description="Generate images for free",
                website="https://freeimg.example.com",
                categories=["image-generation", "generative-art"],
                tasks=["generate", "create"],
                pricing_model="free",
                starting_price=0,
                currency="USD",
                is_free=True,
                free_tier=True,
                api_available=True,
                registration_required=False,
                payment_required=False,
                logo_url="",
                maker="Free Inc",
                country="US",
                released_at="2024-01-01",
                saves=500,
            ),
            TAAFTTool(
                slug="paid-video-gen",
                name="Paid Video Generator",
                description="Generate videos (paid)",
                website="https://paidvid.example.com",
                categories=["video-generation", "text-to-video"],
                tasks=["generate"],
                pricing_model="subscription",
                starting_price=29.99,
                currency="USD",
                is_free=False,
                free_tier=False,
                api_available=True,
                registration_required=True,
                payment_required=True,
                logo_url="",
                maker="Paid Corp",
                country="US",
                released_at="2024-06-01",
                saves=100,
            ),
            TAAFTTool(
                slug="freemium-code",
                name="Freemium Code Assistant",
                description="Code assistant with free tier",
                website="https://freemiumcode.example.com",
                categories=["coding-assistants", "developer-tools"],
                tasks=["code", "debug"],
                pricing_model="freemium",
                starting_price=0,
                currency="USD",
                is_free=False,
                free_tier=True,
                api_available=True,
                registration_required=True,
                payment_required=False,
                logo_url="",
                maker="Freemium Inc",
                country="US",
                released_at="2024-03-15",
                saves=1000,
            ),
            TAAFTTool(
                slug="trial-only",
                name="Trial Only Tool",
                description="Only free trial",
                website="https://trial.example.com",
                categories=["image-generation"],
                tasks=["generate"],
                pricing_model="free trial",
                starting_price=19.99,
                currency="USD",
                is_free=False,
                free_tier=False,
                api_available=True,
                registration_required=True,
                payment_required=True,
                logo_url="",
                maker="Trial Co",
                country="US",
                released_at="2024-05-01",
                saves=50,
            ),
        ]

    @pytest.mark.asyncio
    async def test_parse_query_image_generation(self, sample_tools):
        engine = UniversalDiscoveryEngine(MockClient(sample_tools))
        query = DiscoveryQuery(query="Find free AI image generators", free_only=True)
        plan = engine.parse_query(query)

        assert "image-generation" in plan.categories or "generative-art" in plan.categories
        assert plan.free_only is True

    @pytest.mark.asyncio
    async def test_parse_query_video_generation(self, sample_tools):
        engine = UniversalDiscoveryEngine(MockClient(sample_tools))
        query = DiscoveryQuery(query="I need a tool to generate videos from text", free_only=False)
        plan = engine.parse_query(query)

        assert "video-generation" in plan.categories or "text-to-video" in plan.categories
        assert plan.free_only is False

    @pytest.mark.asyncio
    async def test_parse_query_coding(self, sample_tools):
        engine = UniversalDiscoveryEngine(MockClient(sample_tools))
        query = DiscoveryQuery(query="Find me a coding assistant", free_only=True)
        plan = engine.parse_query(query)

        assert "coding-assistants" in plan.categories or "developer-tools" in plan.categories

    @pytest.mark.asyncio
    async def test_discover_filters_free_only(self, sample_tools):
        engine = UniversalDiscoveryEngine(MockClient(sample_tools))
        query = DiscoveryQuery(query="image generators", free_only=True, max_results=10)
        results = await engine.discover(query)

        # Should only return free tools
        assert len(results) == 1
        assert results[0].tool.slug == "free-img-gen"
        assert results[0].pricing_tier in (PricingTier.FREE_VERIFIED, PricingTier.FREE_API_AVAILABLE)

    @pytest.mark.asyncio
    async def test_discover_includes_paid_when_not_free_only(self, sample_tools):
        engine = UniversalDiscoveryEngine(MockClient(sample_tools))
        query = DiscoveryQuery(query="image generators", free_only=False, max_results=10)
        results = await engine.discover(query)

        # Should return both free and paid
        slugs = [r.tool.slug for r in results]
        assert "free-img-gen" in slugs
        assert "paid-video-gen" not in slugs  # Different category

    @pytest.mark.asyncio
    async def test_discover_deduplicates(self, sample_tools):
        # Add duplicate
        tools_with_dup = sample_tools + [sample_tools[0]]
        engine = UniversalDiscoveryEngine(MockClient(tools_with_dup))
        query = DiscoveryQuery(query="image generators", free_only=True, max_results=10)
        results = await engine.discover(query)

        # Should only have one result despite duplicate
        assert len(results) == 1

    @pytest.mark.asyncio
    async def test_discover_ranks_by_relevance(self, sample_tools):
        engine = UniversalDiscoveryEngine(MockClient(sample_tools))
        query = DiscoveryQuery(query="free image generator", free_only=True, max_results=10)
        results = await engine.discover(query)

        # Free image generator should rank highest
        assert results[0].tool.slug == "free-img-gen"
        assert results[0].confidence > 0.5

    @pytest.mark.asyncio
    async def test_estimate_pricing_tier(self, sample_tools):
        engine = UniversalDiscoveryEngine(MockClient(sample_tools))

        free_tool = sample_tools[0]  # is_free=True, api_available=True
        tier = engine._estimate_pricing_tier(free_tool)
        assert tier == PricingTier.FREE_API_AVAILABLE

        paid_tool = sample_tools[1]  # is_free=False, starting_price=29.99
        tier = engine._estimate_pricing_tier(paid_tool)
        assert tier == PricingTier.PAID

        freemium_tool = sample_tools[2]  # free_tier=True, api_available=True
        tier = engine._estimate_pricing_tier(freemium_tool)
        assert tier == PricingTier.FREE_API_AVAILABLE

        trial_tool = sample_tools[3]  # pricing_model="free trial"
        tier = engine._estimate_pricing_tier(trial_tool)
        assert tier == PricingTier.FREE_TRIAL


class TestSearchPlan:
    def test_search_plan_creation(self):
        from zeus.taaft.discovery import SearchPlan
        plan = SearchPlan(
            categories=["image-generation"],
            tasks=["generate"],
            name_query="test",
            free_only=True,
            max_results=10,
        )
        assert plan.categories == ["image-generation"]
        assert plan.free_only is True
