"""Tests for ReefAPI TAAFT client."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from zeus.config import Settings
from zeus.taaft.client import (
    ReefAPIClient,
    ReefAPIError,
    ReefAPIAuthError,
    ReefAPICreditError,
    ReefAPIRateLimitError,
    ReefAPITransientError,
    TAAFTTool,
)


@pytest.fixture
def mock_settings():
    settings = MagicMock(spec=Settings)
    settings.reef = MagicMock()
    settings.reef.api_key = "test-key"
    settings.reef.base_url = "https://api.reefapi.com/theresanaiforthat/v1"
    settings.reef.credit_check_url = "https://api.reefapi.com/account/v1/credits"
    return settings


@pytest.fixture
def client(mock_settings):
    with patch("zeus.taaft.client.get_settings", return_value=mock_settings):
        c = ReefAPIClient(api_key="test-key")
        return c


class TestReefAPIClient:
    @pytest.mark.asyncio
    async def test_init_without_key(self, mock_settings):
        mock_settings.reef.api_key = None
        with patch("zeus.taaft.client.get_settings", return_value=mock_settings):
            c = ReefAPIClient()
            assert not c.is_configured

    @pytest.mark.asyncio
    async def test_search_tools_success(self, client):
        mock_response = {
            "ok": True,
            "data": {
                "tools": [
                    {
                        "slug": "test-tool",
                        "name": "Test Tool",
                        "description": "A test tool",
                        "website": "https://example.com",
                        "categories": ["image-generation"],
                        "tasks": ["generate"],
                        "pricing_model": "free",
                        "starting_price": 0,
                        "currency": "USD",
                        "is_free": True,
                        "free_tier": True,
                        "api_available": True,
                        "registration_required": False,
                        "payment_required": False,
                        "logo_url": "",
                        "maker": "Test Maker",
                        "country": "US",
                        "released_at": "2024-01-01",
                        "saves": 100,
                    }
                ],
                "next_cursor": "abc123",
                "has_more": True,
            },
            "meta": {},
            "error": None,
        }

        with patch.object(client, "_request_with_retry", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = type("Response", (), mock_response)()
            tools, next_cursor, has_more = await client.search_tools(page_size=10)

            assert len(tools) == 1
            assert tools[0].slug == "test-tool"
            assert tools[0].name == "Test Tool"
            assert next_cursor == "abc123"
            assert has_more is True

    @pytest.mark.asyncio
    async def test_search_tools_auth_error(self, client):
        with patch.object(client, "_request_with_retry", new_callable=AsyncMock) as mock_request:
            mock_request.side_effect = ReefAPIAuthError()
            with pytest.raises(ReefAPIAuthError):
                await client.search_tools()

    @pytest.mark.asyncio
    async def test_search_tools_credit_error(self, client):
        with patch.object(client, "_request_with_retry", new_callable=AsyncMock) as mock_request:
            mock_request.side_effect = ReefAPICreditError()
            with pytest.raises(ReefAPICreditError):
                await client.search_tools()

    @pytest.mark.asyncio
    async def test_search_tools_rate_limit(self, client):
        with patch.object(client, "_request_with_retry", new_callable=AsyncMock) as mock_request:
            mock_request.side_effect = ReefAPIRateLimitError(retry_after=30.0)
            with pytest.raises(ReefAPIRateLimitError) as exc:
                await client.search_tools()
            assert exc.value.retry_after == 30.0

    @pytest.mark.asyncio
    async def test_get_tool_success(self, client):
        mock_response = {
            "ok": True,
            "data": {
                "slug": "test-tool",
                "name": "Test Tool",
                "description": "A test tool",
                "website": "https://example.com",
                "categories": ["image-generation"],
                "tasks": ["generate"],
                "pricing_model": "free",
                "starting_price": 0,
                "currency": "USD",
                "is_free": True,
                "free_tier": True,
                "api_available": True,
                "registration_required": False,
                "payment_required": False,
                "logo_url": "",
                "maker": "Test Maker",
                "country": "US",
                "released_at": "2024-01-01",
                "saves": 100,
            },
            "meta": {},
            "error": None,
        }

        with patch.object(client, "_request_with_retry", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = type("Response", (), mock_response)()
            tool = await client.get_tool("test-tool")

            assert tool.slug == "test-tool"
            assert tool.name == "Test Tool"

    @pytest.mark.asyncio
    async def test_get_categories_success(self, client):
        mock_response = {
            "ok": True,
            "data": {
                "categories": [
                    {"id": "image-generation", "name": "Image Generation", "slug": "image-generation"},
                    {"id": "text-to-video", "name": "Text to Video", "slug": "text-to-video"},
                ]
            },
            "meta": {},
            "error": None,
        }

        with patch.object(client, "_request_with_retry", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = type("Response", (), mock_response)()
            categories = await client.get_categories()

            assert len(categories.categories) == 2
            assert categories.categories[0]["id"] == "image-generation"

    @pytest.mark.asyncio
    async def test_check_credits(self, client):
        with patch.object(client, "_ensure_client", new_callable=AsyncMock) as mock_ensure:
            mock_http = AsyncMock()
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json = MagicMock(return_value={"remaining": 100, "total": 1000})
            mock_http.get = AsyncMock(return_value=mock_resp)
            mock_ensure.return_value = mock_http

            credits = await client.check_credits()
            assert credits.remaining == 100
            assert credits.total == 1000

    @pytest.mark.asyncio
    async def test_get_today_success(self, client):
        mock_response = {
            "ok": True,
            "data": {
                "tools": [
                    {
                        "slug": "new-tool",
                        "name": "New Tool",
                        "description": "Just released",
                        "website": "https://new.example.com",
                        "categories": ["video-generation"],
                        "tasks": ["generate"],
                        "pricing_model": "free",
                        "starting_price": 0,
                        "currency": "USD",
                        "is_free": True,
                        "free_tier": True,
                        "api_available": True,
                        "registration_required": False,
                        "payment_required": False,
                        "logo_url": "",
                        "maker": "New Maker",
                        "country": "US",
                        "released_at": "2024-12-11",
                        "saves": 5,
                    }
                ]
            },
            "meta": {},
            "error": None,
        }

        with patch.object(client, "_request_with_retry", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = type("Response", (), mock_response)()
            tools = await client.get_today(page_size=5)

            assert len(tools) == 1
            assert tools[0].slug == "new-tool"

    @pytest.mark.asyncio
    async def test_retry_on_transient_error(self, client):
        call_count = 0

        async def mock_post(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise httpx.ConnectError("Connection failed")
            mock_resp = type("Response", (), {
                "status_code": 200,
                "headers": {},
                "json": lambda *a, **kw: {"ok": True, "data": {"tools": [], "next_cursor": None, "has_more": False}, "meta": {}, "error": None},
            })()
            return mock_resp

        with patch.object(client, "_ensure_client", new_callable=AsyncMock) as mock_ensure:
            mock_http = AsyncMock()
            mock_http.post = mock_post
            mock_ensure.return_value = mock_http

            tools, _, _ = await client.search_tools(page_size=1)
            assert call_count == 3
            assert tools == []

    @pytest.mark.asyncio
    async def test_stats_tracking(self, client):
        call_count = 0

        async def mock_post(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            mock_resp = type("Response", (), {
                "status_code": 200,
                "headers": {},
                "json": lambda *a, **kw: {"ok": True, "data": {"tools": [], "next_cursor": None, "has_more": False}, "meta": {}, "error": None},
            })()
            return mock_resp

        with patch.object(client, "_ensure_client", new_callable=AsyncMock) as mock_ensure:
            mock_http = AsyncMock()
            mock_http.post = mock_post
            mock_ensure.return_value = mock_http

            await client.search_tools()
            await client.search_tools()

            stats = client.get_stats()
            assert stats["call_count"] == 2
            assert stats["estimated_credits_consumed"] == 4  # 2 credits per search


class TestTAAFTTool:
    def test_tool_model_validation(self):
        tool = TAAFTTool(
            slug="test",
            name="Test Tool",
            description="A tool",
            website="https://example.com",
            categories=["image-generation"],
            tasks=["generate"],
            pricing_model="free",
            starting_price=0,
            currency="USD",
            is_free=True,
            free_tier=True,
            api_available=True,
            registration_required=False,
            payment_required=False,
            logo_url="",
            maker="Maker",
            country="US",
            released_at="2024-01-01",
            saves=100,
        )
        assert tool.slug == "test"
        assert tool.is_free is True


class TestErrorHierarchy:
    def test_reef_api_error_attributes(self):
        err = ReefAPIError("test", status_code=500, retryable=True)
        assert err.status_code == 500
        assert err.retryable is True

    def test_auth_error_not_retryable(self):
        err = ReefAPIAuthError()
        assert err.status_code == 401
        assert err.retryable is False

    def test_credit_error_not_retryable(self):
        err = ReefAPICreditError()
        assert err.status_code == 402
        assert err.retryable is False

    def test_rate_limit_error_retryable(self):
        err = ReefAPIRateLimitError(retry_after=45.0)
        assert err.status_code == 429
        assert err.retryable is True
        assert err.retry_after == 45.0

    def test_transient_error_retryable(self):
        err = ReefAPITransientError("temp", status_code=503)
        assert err.retryable is True
