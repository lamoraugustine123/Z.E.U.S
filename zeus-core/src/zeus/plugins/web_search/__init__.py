"""Built-in web_search plugin: DuckDuckGo HTML search + page fetch."""

from __future__ import annotations

import re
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
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                resp = await client.get(
                    "https://duckduckgo.com/html/",
                    params={"q": query},
                    headers={"User-Agent": "Mozilla/5.0 ZEUS/0.1"},
                )
                resp.raise_for_status()
            
            html = resp.text
            results = self._parse_results(html, max_results)
            
            return {
                "query": query,
                "results": results,
                "count": len(results),
            }
        except Exception as exc:
            return {"error": str(exc)}

    def _parse_results(self, html: str, max_results: int) -> list[dict[str, str]]:
        """Parse DuckDuckGo HTML results using regex."""
        results = []
        
        # Find all result containers
        result_divs = re.findall(
            r'<div class="result results_links results_links_deep web-result "[^>]*>(.*?)(?=<div class="result results_links|$)',
            html, re.DOTALL
        )
        
        if not result_divs:
            # Fallback: try to find any result divs
            result_divs = re.findall(
                r'<div class="result[^"]*"[^>]*>(.*?)(?=<div class="result|$)',
                html, re.DOTALL
            )
        
        for div_html in result_divs[:max_results]:
            # Extract title from result__title -> result__a
            title_match = re.search(r'class="result__title"[^>]*>\s*<a[^>]*class="result__a"[^>]*>([^<]+)</a>', div_html)
            if not title_match:
                title_match = re.search(r'class="result__title"[^>]*>\s*<a[^>]*>([^<]+)</a>', div_html)
            title = self._clean_html(title_match.group(1)) if title_match else ""
            
            # Extract snippet from result__snippet
            snippet_match = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', div_html, re.DOTALL)
            snippet = self._clean_html(snippet_match.group(1)) if snippet_match else ""
            
            # Extract URL from result__url
            url_match = re.search(r'class="result__url"[^>]*>([^<]+)</a>', div_html)
            url = self._clean_html(url_match.group(1)) if url_match else ""
            
            # Also try to get the actual link href from result__a or result__snippet
            link_match = re.search(r'class="result__a"[^>]*href="([^"]*)"', div_html)
            if not link_match:
                link_match = re.search(r'class="result__snippet"[^>]*href="([^"]*)"', div_html)
            if link_match:
                url = link_match.group(1)
            
            if title and snippet:
                results.append({
                    "title": title[:200],
                    "snippet": snippet[:500],
                    "url": url,
                })
        
        return results[:max_results]

    def _clean_html(self, text: str) -> str:
        """Remove HTML tags and decode entities."""
        # Remove HTML tags
        text = re.sub(r'<[^>]+>', '', text)
        # Decode common HTML entities
        text = text.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
        text = text.replace('&quot;', '"').replace('&#39;', "'").replace('&nbsp;', ' ')
        # Collapse whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        return text
