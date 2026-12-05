"""Built-in web_search plugin: DuckDuckGo HTML search + page fetch."""

from __future__ import annotations

from typing import Any

import httpx

from zeus.plugins.base import Tool, ZeusPlugin


class WebSearchPlugin(ZeusPlugin):
    name = "web_search"
    version = "0.1.0"
    description = "Search the web via DuckDuckGo and fetch page contents"
    capabilities: list[str] = []

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="web.search",
                description="Search the web for a query and return top results.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query"},
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum results to return",
                            "default": 5,
                        },
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
                handler=self._search,
            )
        ]

    async def _search(self, query: str, max_results: int = 5) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    "https://duckduckgo.com/html/",
                    params={"q": query},
                    headers={"User-Agent": "Mozilla/5.0 ZEUS/0.1"},
                )
                resp.raise_for_status()
            # Minimal parse: return raw length indicator; real parsing optional
            return {
                "query": query,
                "results": [],
                "note": "HTML parsing stub - integrate beautifulsoup for real results",
                "status_code": resp.status_code,
            }
        except Exception as exc:
            return {"error": str(exc)}
