"""ReefAPI TAAFT client — backend-only, credit-aware, never exposes keys."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from pydantic import BaseModel, Field

from zeus.config import get_settings

logger = logging.getLogger("zeus.taaft.client")


class ReefAPIError(Exception):
    """Base exception for ReefAPI errors."""

    def __init__(self, message: str, status_code: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class ReefAPIAuthError(ReefAPIError):
    def __init__(self, message: str = "Invalid or missing ReefAPI key"):
        super().__init__(message, status_code=401, retryable=False)


class ReefAPICreditError(ReefAPIError):
    def __init__(self, message: str = "Insufficient ReefAPI credits"):
        super().__init__(message, status_code=402, retryable=False)


class ReefAPIRateLimitError(ReefAPIError):
    def __init__(self, message: str = "ReefAPI rate limit exceeded", retry_after: float = 60.0):
        super().__init__(message, status_code=429, retryable=True)
        self.retry_after = retry_after


class ReefAPITransientError(ReefAPIError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message, status_code=status_code, retryable=True)


class TAAFTTool(BaseModel):
    """Normalized tool from TAAFT search results."""
    slug: str
    name: str
    description: str = ""
    website: str = ""
    categories: list[str] = Field(default_factory=list)
    tasks: list[str] = Field(default_factory=list)
    pricing_model: str = ""
    starting_price: float | None = None
    currency: str = "USD"
    is_free: bool | None = None
    free_tier: bool | None = None
    api_available: bool | None = None
    registration_required: bool | None = None
    payment_required: bool | None = None
    logo_url: str = ""
    maker: str | None = None
    country: str = ""
    released_at: str | None = None
    saves: int = 0
    source: str = "taaft"
    raw: dict[str, Any] = Field(default_factory=dict)


class TAAFTCategories(BaseModel):
    categories: list[dict[str, Any]] = Field(default_factory=list)


class ReefAPIResponse(BaseModel):
    ok: bool = True
    data: dict[str, Any] | list[Any] | None = None
    meta: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


@dataclass
class CreditInfo:
    remaining: int | None = None
    total: int | None = None
    last_checked: float = 0.0


class ReefAPIClient:
    """Async ReefAPI client for There's An AI For That directory."""

    ENDPOINT_TOOLS = "/tools"
    ENDPOINT_TODAY = "/today"
    ENDPOINT_TOOL = "/tool"
    ENDPOINT_CATEGORIES = "/categories"

    # Documented credits per call (subject to change)
    CREDIT_COSTS = {
        ENDPOINT_TOOLS: 2,
        ENDPOINT_TODAY: 2,
        ENDPOINT_TOOL: 3,
        ENDPOINT_CATEGORIES: 1,
    }

    def __init__(self, api_key: str | None = None, base_url: str | None = None, timeout: float = 30.0):
        settings = get_settings()
        self._api_key = api_key or settings.reef.api_key
        self._base_url = base_url or settings.reef.base_url
        self._credit_url = settings.reef.credit_check_url
        self._timeout = timeout
        self._credit_info = CreditInfo()
        self._client: httpx.AsyncClient | None = None
        self._call_count = 0
        self._credits_consumed = 0

        if not self._api_key:
            logger.warning("ReefAPI key not configured — discovery will not work")

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                headers={"x-api-key": self._api_key or "", "Content-Type": "application/json"},
                timeout=httpx.Timeout(self._timeout),
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> "ReefAPIClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    def _estimate_cost(self, endpoint: str) -> int:
        return self.CREDIT_COSTS.get(endpoint, 2)

    def _update_credits_from_response(self, response: httpx.Response) -> None:
        """Extract credit info from response headers or body."""
        # ReefAPI may return credits in headers or meta
        remaining = response.headers.get("x-credits-remaining") or response.headers.get("x-credits-left")
        if remaining is not None:
            try:
                self._credit_info.remaining = int(remaining)
                self._credit_info.last_checked = time.time()
            except ValueError:
                pass
        total = response.headers.get("x-credits-total") or response.headers.get("x-credits-limit")
        if total is not None:
            try:
                self._credit_info.total = int(total)
            except ValueError:
                pass

    def _handle_error(self, response: httpx.Response) -> None:
        """Raise appropriate exception based on status code."""
        self._update_credits_from_response(response)

        if response.status_code == 400:
            raise ReefAPIError(f"Invalid request: {response.text[:200]}", status_code=400, retryable=False)
        if response.status_code == 401:
            raise ReefAPIAuthError()
        if response.status_code == 402:
            raise ReefAPICreditError()
        if response.status_code == 404:
            raise ReefAPIError(f"Resource not found: {response.text[:200]}", status_code=404, retryable=False)
        if response.status_code == 429:
            retry_after = 60.0
            ra = response.headers.get("retry-after")
            if ra:
                try:
                    retry_after = float(ra)
                except ValueError:
                    pass
            raise ReefAPIRateLimitError(retry_after=retry_after)
        if response.status_code in (502, 503, 504):
            raise ReefAPITransientError(f"Upstream error {response.status_code}", status_code=response.status_code)
        if response.status_code >= 400:
            raise ReefAPIError(f"HTTP {response.status_code}: {response.text[:200]}", status_code=response.status_code)

    async def _request_with_retry(
        self,
        method: str,
        endpoint: str,
        json_body: dict[str, Any] | None = None,
        max_retries: int = 3,
    ) -> ReefAPIResponse:
        """Execute request with exponential backoff for retryable errors."""
        if not self._api_key:
            raise ReefAPIAuthError("ReefAPI key not configured (set ZEUS_REEF_API_KEY)")

        estimated_cost = self._estimate_cost(endpoint)
        client = await self._ensure_client()

        last_exception: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                if method.upper() == "POST":
                    response = await client.post(endpoint, json=json_body or {})
                else:
                    response = await client.get(endpoint)

                if response.status_code == 200:
                    self._call_count += 1
                    self._credits_consumed += estimated_cost
                    self._update_credits_from_response(response)

                    try:
                        data = response.json()
                        return ReefAPIResponse.model_validate(data)
                    except Exception as e:
                        raise ReefAPIError(f"Invalid response format: {e}") from e

                self._handle_error(response)

            except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadTimeout) as e:
                last_exception = ReefAPITransientError(f"Network error: {e}")
                if attempt < max_retries:
                    wait = min(2 ** attempt, 10.0)
                    logger.warning("ReefAPI timeout/retry %d/%d after %.1fs", attempt + 1, max_retries, wait)
                    await asyncio.sleep(wait)
                    continue
                raise ReefAPITransientError(f"Request failed after {max_retries} retries: {e}")

            except ReefAPIRateLimitError as e:
                if attempt < max_retries:
                    wait = min(e.retry_after, 30.0)
                    logger.warning("ReefAPI rate limited, waiting %.1fs", wait)
                    await asyncio.sleep(wait)
                    continue
                raise

            except ReefAPIError:
                raise

            except Exception as e:
                last_exception = ReefAPIError(f"Unexpected error: {e}")
                if attempt < max_retries:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise

        raise last_exception or ReefAPIError("Request failed after all retries")

    # --- Public API methods ---

    async def search_tools(
        self,
        page_size: int = 20,
        sort: str = "released",
        order: str = "desc",
        cursor: str | None = None,
        category: str | None = None,
        task_id: str | None = None,
        name: str | None = None,
        since: str | None = None,
        include_maker: bool = False,
    ) -> tuple[list[TAAFTTool], str | None, bool]:
        """Search TAAFT directory. Returns (tools, next_cursor, has_more)."""
        body: dict[str, Any] = {
            "page_size": min(max(1, page_size), 80),
            "sort": sort,
            "order": order,
        }
        if cursor:
            body["cursor"] = cursor
        if category:
            body["category"] = category
        if task_id:
            body["task_id"] = task_id
        if name:
            body["name"] = name
        if since:
            body["since"] = since
        if include_maker:
            body["include_maker"] = True

        response = await self._request_with_retry("POST", self.ENDPOINT_TOOLS, body)

        if not response.ok or response.data is None:
            raise ReefAPIError(f"Search failed: {response.error or 'no data'}")

        data = response.data if isinstance(response.data, dict) else {}
        tools_raw = data.get("tools", [])
        next_cursor = data.get("next_cursor")
        has_more = data.get("has_more", False)

        tools = []
        for t in tools_raw:
            try:
                tools.append(TAAFTTool(
                    slug=t.get("slug", ""),
                    name=t.get("name", ""),
                    description=t.get("description", ""),
                    website=t.get("website", ""),
                    categories=t.get("categories", []),
                    tasks=t.get("tasks", []),
                    pricing_model=t.get("pricing_model", ""),
                    starting_price=t.get("starting_price"),
                    currency=t.get("currency", "USD"),
                    is_free=t.get("is_free"),
                    free_tier=t.get("free_tier"),
                    api_available=t.get("api_available"),
                    registration_required=t.get("registration_required"),
                    payment_required=t.get("payment_required"),
                    logo_url=t.get("logo_url", ""),
                    maker=t.get("maker"),
                    country=t.get("country", ""),
                    released_at=t.get("released_at"),
                    saves=t.get("saves", 0),
                    raw=t,
                ))
            except Exception as e:
                logger.warning("Failed to parse TAAFT tool: %s", e)
                continue

        return tools, next_cursor, has_more

    async def get_today(self, page_size: int = 20) -> list[TAAFTTool]:
        """Get today's newly listed AI tools."""
        body = {"page_size": min(max(1, page_size), 80)}
        response = await self._request_with_retry("POST", self.ENDPOINT_TODAY, body)

        if not response.ok or response.data is None:
            raise ReefAPIError(f"Today failed: {response.error or 'no data'}")

        data = response.data if isinstance(response.data, dict) else {}
        tools_raw = data.get("tools", data.get("today", []))

        tools = []
        for t in tools_raw:
            try:
                tools.append(TAAFTTool(
                    slug=t.get("slug", ""),
                    name=t.get("name", ""),
                    description=t.get("description", ""),
                    website=t.get("website", ""),
                    categories=t.get("categories", []),
                    tasks=t.get("tasks", []),
                    pricing_model=t.get("pricing_model", ""),
                    starting_price=t.get("starting_price"),
                    currency=t.get("currency", "USD"),
                    is_free=t.get("is_free"),
                    free_tier=t.get("free_tier"),
                    api_available=t.get("api_available"),
                    registration_required=t.get("registration_required"),
                    payment_required=t.get("payment_required"),
                    logo_url=t.get("logo_url", ""),
                    maker=t.get("maker"),
                    country=t.get("country", ""),
                    released_at=t.get("released_at"),
                    saves=t.get("saves", 0),
                    raw=t,
                ))
            except Exception as e:
                logger.warning("Failed to parse today's tool: %s", e)
                continue

        return tools

    async def get_tool(self, slug: str) -> TAAFTTool:
        """Get detailed info for a single tool by slug."""
        response = await self._request_with_retry("POST", self.ENDPOINT_TOOL, {"slug": slug})

        if not response.ok or response.data is None:
            raise ReefAPIError(f"Tool not found: {response.error or slug}")

        t = response.data if isinstance(response.data, dict) else {}
        return TAAFTTool(
            slug=t.get("slug", slug),
            name=t.get("name", ""),
            description=t.get("description", ""),
            website=t.get("website", ""),
            categories=t.get("categories", []),
            tasks=t.get("tasks", []),
            pricing_model=t.get("pricing_model", ""),
            starting_price=t.get("starting_price"),
            currency=t.get("currency", "USD"),
            is_free=t.get("is_free"),
            free_tier=t.get("free_tier"),
            api_available=t.get("api_available"),
            registration_required=t.get("registration_required"),
            payment_required=t.get("payment_required"),
            logo_url=t.get("logo_url", ""),
            maker=t.get("maker"),
            country=t.get("country", ""),
            released_at=t.get("released_at"),
            saves=t.get("saves", 0),
            raw=t,
        )

    async def get_categories(self) -> TAAFTCategories:
        """Get available TAAFT categories."""
        response = await self._request_with_retry("POST", self.ENDPOINT_CATEGORIES, {})

        if not response.ok or response.data is None:
            raise ReefAPIError(f"Categories failed: {response.error or 'no data'}")

        data = response.data if isinstance(response.data, dict) else {}
        return TAAFTCategories(categories=data.get("categories", []))

    async def check_credits(self) -> CreditInfo:
        """Check remaining ReefAPI credits."""
        if not self._api_key:
            return self._credit_info

        try:
            client = await self._ensure_client()
            response = await client.get(self._credit_url)
            if response.status_code == 200:
                data = response.json()
                # Response format may vary
                if isinstance(data, dict):
                    self._credit_info.remaining = data.get("remaining") or data.get("credits_remaining")
                    self._credit_info.total = data.get("total") or data.get("credits_total")
                    self._credit_info.last_checked = time.time()
        except Exception as e:
            logger.warning("Failed to check ReefAPI credits: %s", e)

        return self._credit_info

    def get_stats(self) -> dict[str, Any]:
        return {
            "configured": self.is_configured,
            "call_count": self._call_count,
            "estimated_credits_consumed": self._credits_consumed,
            "credit_info": {
                "remaining": self._credit_info.remaining,
                "total": self._credit_info.total,
                "last_checked": self._credit_info.last_checked,
            },
        }


_client: ReefAPIClient | None = None


def get_reef_client() -> ReefAPIClient:
    """Singleton ReefAPI client."""
    global _client
    if _client is None:
        _client = ReefAPIClient()
    return _client


async def close_reef_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
