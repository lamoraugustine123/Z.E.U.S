"""Universal Discovery Engine — NL query → TAAFT search → ranked candidates."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

from zeus.config import get_settings
from zeus.taaft.client import ReefAPIClient, TAAFTTool, get_reef_client
from zeus.taaft.models import (
    CapabilityCategory,
    DiscoveredTool,
    DiscoveryQuery,
    DiscoveryResult,
    PricingTier,
)

logger = logging.getLogger("zeus.taaft.discovery")


# Mapping from natural language terms to TAAFT categories/tasks
CATEGORY_KEYWORDS = {
    CapabilityCategory.IMAGE_GENERATION: [
        "image", "picture", "photo", "art", "illustration", "draw", "generate image",
        "text to image", "img", "visual", "graphic", "design", "logo", "avatar",
    ],
    CapabilityCategory.IMAGE_EDITING: [
        "edit image", "edit photo", "remove background", "upscale", "enhance",
        "retouch", "inpaint", "outpaint", "image edit", "photo edit",
    ],
    CapabilityCategory.VIDEO_GENERATION: [
        "video", "movie", "clip", "animation", "text to video", "generate video",
        "video gen", "vid", "motion", "cinematic",
    ],
    CapabilityCategory.VIDEO_EDITING: [
        "edit video", "video edit", "trim", "cut video", "caption", "subtitle",
        "video editor", "montage",
    ],
    CapabilityCategory.CODING: [
        "code", "programming", "developer", "software", "github", "copilot",
        "ide", "debug", "refactor", "write code", "coding assistant",
    ],
    CapabilityCategory.RESEARCH: [
        "research", "search", "find info", "fact check", "academic", "paper",
        "literature", "analysis", "deep research",
    ],
    CapabilityCategory.CHAT: [
        "chat", "conversation", "assistant", "llm", "language model", "talk",
        "converse", "chatbot",
    ],
    CapabilityCategory.REASONING: [
        "reasoning", "logic", "think", "solve", "math", "puzzle", "analytical",
    ],
    CapabilityCategory.SPEECH_TO_TEXT: [
        "transcribe", "speech to text", "stt", "voice to text", "audio to text",
        "dictation", "subtitles from audio",
    ],
    CapabilityCategory.TEXT_TO_SPEECH: [
        "text to speech", "tts", "voice", "speak", "read aloud", "narration",
        "audio generation", "voice synthesis",
    ],
    CapabilityCategory.AUDIO_GENERATION: [
        "audio", "sound", "sound effect", "generate audio", "voice clone",
        "audio gen",
    ],
    CapabilityCategory.MUSIC_GENERATION: [
        "music", "song", "compose", "melody", "beat", "generate music",
        "ai music", "music generation",
    ],
    CapabilityCategory.DOCUMENT_PROCESSING: [
        "document", "pdf", "extract", "summarize", "ocr", "parse document",
        "read pdf", "document ai",
    ],
    CapabilityCategory.DOCUMENT_GENERATION: [
        "write document", "generate document", "create doc", "report",
        "proposal", "contract", "letter",
    ],
    CapabilityCategory.PRESENTATION_GENERATION: [
        "presentation", "slides", "powerpoint", "ppt", "keynote", "deck",
        "slide deck", "generate slides",
    ],
    CapabilityCategory.SPREADSHEET_GENERATION: [
        "spreadsheet", "excel", "sheet", "csv", "table", "data table",
        "generate spreadsheet",
    ],
    CapabilityCategory.DATA_ANALYSIS: [
        "analyze data", "data analysis", "visualize", "chart", "graph",
        "dashboard", "analytics", "bi",
    ],
    CapabilityCategory.WEB_AUTOMATION: [
        "automate website", "web automation", "scrape", "crawl", "form fill",
        "web task", "browser automation",
    ],
    CapabilityCategory.BROWSER_AUTOMATION: [
        "browser automation", "playwright", "selenium", "puppeteer",
        "headless browser", "browser task",
    ],
    CapabilityCategory.WORKFLOW_AUTOMATION: [
        "workflow", "automation", "zapier", "n8n", "make", "integration",
        "workflow automation", "rpa",
    ],
    CapabilityCategory.EDUCATION: [
        "learn", "tutor", "education", "course", "study", "teach",
        "homework", "explain",
    ],
    CapabilityCategory.TRANSLATION: [
        "translate", "translation", "language", "localize", "multilingual",
    ],
    CapabilityCategory.BUSINESS: [
        "business", "crm", "sales", "marketing", "email", "lead",
        "productivity", "team",
    ],
}

# Reverse mapping: category → TAAFT category slugs
TAAFT_CATEGORY_MAP = {
    CapabilityCategory.IMAGE_GENERATION: ["image-generation", "generative-art", "design-tools"],
    CapabilityCategory.IMAGE_EDITING: ["image-editing", "photo-editing", "background-removal"],
    CapabilityCategory.VIDEO_GENERATION: ["video-generation", "text-to-video", "animation"],
    CapabilityCategory.VIDEO_EDITING: ["video-editing", "video-tools"],
    CapabilityCategory.CODING: ["coding-assistants", "developer-tools", "code-generation"],
    CapabilityCategory.RESEARCH: ["research", "search-engines", "academic-tools"],
    CapabilityCategory.CHAT: ["chatbots", "conversational-ai"],
    CapabilityCategory.REASONING: ["reasoning", "math-ai"],
    CapabilityCategory.SPEECH_TO_TEXT: ["speech-to-text", "transcription", "voice-recognition"],
    CapabilityCategory.TEXT_TO_SPEECH: ["text-to-speech", "voice-synthesis", "tts"],
    CapabilityCategory.AUDIO_GENERATION: ["audio-generation", "sound-design"],
    CapabilityCategory.MUSIC_GENERATION: ["music-generation", "audio-tools"],
    CapabilityCategory.DOCUMENT_PROCESSING: ["document-processing", "pdf-tools", "ocr"],
    CapabilityCategory.DOCUMENT_GENERATION: ["document-generation", "writing-assistants"],
    CapabilityCategory.PRESENTATION_GENERATION: ["presentation-tools", "slide-generation"],
    CapabilityCategory.SPREADSHEET_GENERATION: ["spreadsheet-tools", "data-tools"],
    CapabilityCategory.DATA_ANALYSIS: ["data-analysis", "visualization", "business-intelligence"],
    CapabilityCategory.WEB_AUTOMATION: ["web-automation", "scraping", "browser-automation"],
    CapabilityCategory.BROWSER_AUTOMATION: ["browser-automation", "web-automation"],
    CapabilityCategory.WORKFLOW_AUTOMATION: ["workflow-automation", "integration-platforms"],
    CapabilityCategory.EDUCATION: ["education", "learning", "tutoring"],
    CapabilityCategory.TRANSLATION: ["translation", "localization"],
    CapabilityCategory.BUSINESS: ["business-tools", "productivity", "marketing"],
}


@dataclass
class SearchPlan:
    """Plan for executing a TAAFT search."""
    categories: list[str]
    tasks: list[str]
    name_query: str | None
    free_only: bool
    max_results: int


class UniversalDiscoveryEngine:
    """Converts natural language into TAAFT searches and ranks results."""

    def __init__(self, client: ReefAPIClient | None = None):
        self._client = client or get_reef_client()

    def parse_query(self, query: DiscoveryQuery) -> SearchPlan:
        """Analyze natural language query and produce search plan."""
        q = query.query.lower()
        categories: set[str] = set()
        tasks: set[str] = set()

        # Match keywords to capabilities
        for capability, keywords in CATEGORY_KEYWORDS.items():
            if any(kw in q for kw in keywords):
                categories.update(TAAFT_CATEGORY_MAP.get(capability, []))

        # Also check explicit category hint
        if query.category_hint:
            categories.add(query.category_hint)

        # Check capability hints
        if query.capability_hint:
            for cap in query.capability_hint:
                categories.update(TAAFT_CATEGORY_MAP.get(cap, []))

        # Extract potential name query (quoted terms or after "find/called/named")
        name_match = re.search(r'(?:find|called|named|called)\s+["\']([^"\']+)["\']', q)
        name_query = name_match.group(1) if name_match else None

        # If no categories matched, search broadly
        if not categories:
            categories.add("all")

        return SearchPlan(
            categories=list(categories),
            tasks=list(tasks),
            name_query=name_query,
            free_only=query.free_only,
            max_results=query.max_results,
        )

    def _tool_matches_free_filter(self, tool: TAAFTTool, free_only: bool) -> bool:
        if not free_only:
            return True
        # TAAFT signals for genuinely free (not just trial)
        if tool.is_free is True:
            return True
        if tool.free_tier is True and (tool.starting_price is None or tool.starting_price == 0):
            return True
        if tool.pricing_model:
            pm = tool.pricing_model.lower()
            # Explicit free model but not trial
            if "free" in pm and "trial" not in pm:
                return True
        if tool.starting_price is not None and tool.starting_price == 0:
            return True
        return False

    def _score_tool(self, tool: TAAFTTool, plan: SearchPlan, query: DiscoveryQuery) -> float:
        """Score a tool 0-1 based on relevance."""
        score = 0.0

        # Category match
        tool_cats = set(c.lower() for c in tool.categories)
        plan_cats = set(c.lower() for c in plan.categories)
        if plan_cats and tool_cats & plan_cats:
            score += 0.4

        # Name query match
        if plan.name_query and plan.name_query.lower() in tool.name.lower():
            score += 0.3

        # Free tier preference
        if plan.free_only:
            if tool.is_free is True:
                score += 0.2
            elif tool.free_tier is True:
                score += 0.15
            elif tool.pricing_model and "free" in tool.pricing_model.lower():
                score += 0.1

        # API availability bonus
        if tool.api_available is True:
            score += 0.1

        # Saves/popularity
        if tool.saves > 100:
            score += 0.05
        elif tool.saves > 10:
            score += 0.02

        # Recency
        if tool.released_at:
            # Could parse and score newer higher
            pass

        return min(1.0, score)

    def _deduplicate_tools(self, tools: list[TAAFTTool]) -> list[TAAFTTool]:
        """Remove duplicates by slug, keeping highest quality entry."""
        seen: dict[str, TAAFTTool] = {}
        for tool in tools:
            slug = tool.slug.lower()
            if slug not in seen:
                seen[slug] = tool
            else:
                # Keep the one with more complete data
                existing = seen[slug]
                if len(tool.description) > len(existing.description):
                    seen[slug] = tool
        return list(seen.values())

    async def discover(self, query: DiscoveryQuery) -> list[DiscoveryResult]:
        """Execute discovery for a natural language query."""
        plan = self.parse_query(query)
        all_tools: list[TAAFTTool] = []

        # Search each category
        for category in plan.categories:
            try:
                tools, _, _ = await self._client.search_tools(
                    page_size=min(plan.max_results, 40),
                    category=category if category != "all" else None,
                    name=plan.name_query,
                )
                all_tools.extend(tools)
            except Exception as e:
                logger.warning("Search failed for category %s: %s", category, e)

        # Deduplicate
        tools = self._deduplicate_tools(all_tools)

        # Filter free if requested
        if plan.free_only:
            tools = [t for t in tools if self._tool_matches_free_filter(t, True)]

        # Score and rank
        scored = [(self._score_tool(t, plan, query), t) for t in tools]
        scored.sort(key=lambda x: x[0], reverse=True)

        # Convert to results
        results = []
        for score, tool in scored[:plan.max_results]:
            pricing_tier = self._estimate_pricing_tier(tool)
            results.append(DiscoveryResult(
                tool=self._tool_to_dto(tool),
                match_reason=self._match_reason(tool, plan),
                confidence=score,
                pricing_tier=pricing_tier,
                verification_summary={},  # Filled by verifier later
                integration_ready=False,  # Filled by integration manager later
            ))

        return results

    def _estimate_pricing_tier(self, tool: TAAFTTool) -> PricingTier:
        if tool.is_free is True and tool.api_available is True:
            return PricingTier.FREE_API_AVAILABLE
        if tool.is_free is True:
            return PricingTier.FREE_VERIFIED
        if tool.free_tier is True and tool.api_available is True:
            return PricingTier.FREE_API_AVAILABLE
        if tool.free_tier is True:
            return PricingTier.FREE_WEBSITE_ONLY
        if tool.pricing_model:
            pm = tool.pricing_model.lower()
            if "freemium" in pm:
                return PricingTier.FREEMIUM
            if "free trial" in pm or "trial" in pm:
                return PricingTier.FREE_TRIAL
            if "free" in pm:
                return PricingTier.FREE_WEBSITE_ONLY
        if tool.starting_price is not None:
            if tool.starting_price == 0:
                return PricingTier.FREE_WEBSITE_ONLY
            return PricingTier.PAID
        return PricingTier.UNKNOWN

    def _match_reason(self, tool: TAAFTTool, plan: SearchPlan) -> str:
        reasons = []
        if plan.name_query and plan.name_query.lower() in tool.name.lower():
            reasons.append(f"name matches '{plan.name_query}'")
        if plan.categories:
            matched = set(c.lower() for c in tool.categories) & set(c.lower() for c in plan.categories)
            if matched:
                reasons.append(f"category: {', '.join(matched)}")
        if tool.is_free:
            reasons.append("marked free")
        elif tool.free_tier:
            reasons.append("has free tier")
        return "; ".join(reasons) or "general match"

    def _tool_to_dto(self, tool: TAAFTTool):
        from zeus.taaft.models import DiscoveredToolDTO
        return DiscoveredToolDTO(
            id=tool.slug,
            slug=tool.slug,
            name=tool.name,
            description=tool.description,
            official_website=tool.website,
            categories=tool.categories,
            tasks=tool.tasks,
            capabilities=[],  # Filled by capability registry
            directory_pricing_model=tool.pricing_model,
            directory_starting_price=tool.starting_price,
            directory_currency=tool.currency,
            pricing_tier=self._estimate_pricing_tier(tool).value,
            is_free=tool.is_free,
            free_tier=tool.free_tier,
            api_available=tool.api_available,
            registration_required=tool.registration_required,
            payment_required=tool.payment_required,
            logo_url=tool.logo_url,
            maker=tool.maker,
            country=tool.country,
            released_at=tool.released_at,
            saves=tool.saves,
            discovery_date=__import__("datetime").datetime.utcnow(),
            last_verified_at=None,
            verification_status={},
        )
