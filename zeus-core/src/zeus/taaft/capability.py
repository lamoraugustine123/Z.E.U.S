"""Capability Registry — normalized classification of AI capabilities."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CapabilityCategory(str, Enum):
    """Normalized capability categories (TAAFT + ZEUS)."""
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


# Human-readable labels
CATEGORY_LABELS = {
    CapabilityCategory.IMAGE_GENERATION: "Image Generation",
    CapabilityCategory.IMAGE_EDITING: "Image Editing",
    CapabilityCategory.VIDEO_GENERATION: "Video Generation",
    CapabilityCategory.VIDEO_EDITING: "Video Editing",
    CapabilityCategory.CODING: "Coding & Development",
    CapabilityCategory.RESEARCH: "Research & Search",
    CapabilityCategory.CHAT: "Chat & Conversation",
    CapabilityCategory.REASONING: "Reasoning & Logic",
    CapabilityCategory.SPEECH_TO_TEXT: "Speech to Text",
    CapabilityCategory.TEXT_TO_SPEECH: "Text to Speech",
    CapabilityCategory.AUDIO_GENERATION: "Audio Generation",
    CapabilityCategory.MUSIC_GENERATION: "Music Generation",
    CapabilityCategory.DOCUMENT_PROCESSING: "Document Processing",
    CapabilityCategory.DOCUMENT_GENERATION: "Document Generation",
    CapabilityCategory.PRESENTATION_GENERATION: "Presentation Generation",
    CapabilityCategory.SPREADSHEET_GENERATION: "Spreadsheet Generation",
    CapabilityCategory.DATA_ANALYSIS: "Data Analysis & Visualization",
    CapabilityCategory.WEB_AUTOMATION: "Web Automation",
    CapabilityCategory.BROWSER_AUTOMATION: "Browser Automation",
    CapabilityCategory.WORKFLOW_AUTOMATION: "Workflow Automation",
    CapabilityCategory.EDUCATION: "Education & Tutoring",
    CapabilityCategory.TRANSLATION: "Translation & Localization",
    CapabilityCategory.BUSINESS: "Business & Productivity",
    CapabilityCategory.OTHER: "Other",
}


# Icons for UI
CATEGORY_ICONS = {
    CapabilityCategory.IMAGE_GENERATION: "🎨",
    CapabilityCategory.IMAGE_EDITING: "✂️",
    CapabilityCategory.VIDEO_GENERATION: "🎬",
    CapabilityCategory.VIDEO_EDITING: "🎞️",
    CapabilityCategory.CODING: "💻",
    CapabilityCategory.RESEARCH: "🔍",
    CapabilityCategory.CHAT: "💬",
    CapabilityCategory.REASONING: "🧠",
    CapabilityCategory.SPEECH_TO_TEXT: "🎙️",
    CapabilityCategory.TEXT_TO_SPEECH: "🔊",
    CapabilityCategory.AUDIO_GENERATION: "🎵",
    CapabilityCategory.MUSIC_GENERATION: "🎶",
    CapabilityCategory.DOCUMENT_PROCESSING: "📄",
    CapabilityCategory.DOCUMENT_GENERATION: "📝",
    CapabilityCategory.PRESENTATION_GENERATION: "📊",
    CapabilityCategory.SPREADSHEET_GENERATION: "📈",
    CapabilityCategory.DATA_ANALYSIS: "📉",
    CapabilityCategory.WEB_AUTOMATION: "🌐",
    CapabilityCategory.BROWSER_AUTOMATION: "🖥️",
    CapabilityCategory.WORKFLOW_AUTOMATION: "⚙️",
    CapabilityCategory.EDUCATION: "🎓",
    CapabilityCategory.TRANSLATION: "🌍",
    CapabilityCategory.BUSINESS: "💼",
    CapabilityCategory.OTHER: "📦",
}


# TAAFT category/task mapping to our capabilities
TAAFT_TO_CAPABILITY = {
    # Categories
    "image-generation": CapabilityCategory.IMAGE_GENERATION,
    "generative-art": CapabilityCategory.IMAGE_GENERATION,
    "design-tools": CapabilityCategory.IMAGE_GENERATION,
    "image-editing": CapabilityCategory.IMAGE_EDITING,
    "photo-editing": CapabilityCategory.IMAGE_EDITING,
    "background-removal": CapabilityCategory.IMAGE_EDITING,
    "video-generation": CapabilityCategory.VIDEO_GENERATION,
    "text-to-video": CapabilityCategory.VIDEO_GENERATION,
    "animation": CapabilityCategory.VIDEO_GENERATION,
    "video-editing": CapabilityCategory.VIDEO_EDITING,
    "video-tools": CapabilityCategory.VIDEO_EDITING,
    "coding-assistants": CapabilityCategory.CODING,
    "developer-tools": CapabilityCategory.CODING,
    "code-generation": CapabilityCategory.CODING,
    "research": CapabilityCategory.RESEARCH,
    "search-engines": CapabilityCategory.RESEARCH,
    "academic-tools": CapabilityCategory.RESEARCH,
    "chatbots": CapabilityCategory.CHAT,
    "conversational-ai": CapabilityCategory.CHAT,
    "reasoning": CapabilityCategory.REASONING,
    "math-ai": CapabilityCategory.REASONING,
    "speech-to-text": CapabilityCategory.SPEECH_TO_TEXT,
    "transcription": CapabilityCategory.SPEECH_TO_TEXT,
    "voice-recognition": CapabilityCategory.SPEECH_TO_TEXT,
    "text-to-speech": CapabilityCategory.TEXT_TO_SPEECH,
    "voice-synthesis": CapabilityCategory.TEXT_TO_SPEECH,
    "tts": CapabilityCategory.TEXT_TO_SPEECH,
    "audio-generation": CapabilityCategory.AUDIO_GENERATION,
    "sound-design": CapabilityCategory.AUDIO_GENERATION,
    "music-generation": CapabilityCategory.MUSIC_GENERATION,
    "audio-tools": CapabilityCategory.AUDIO_GENERATION,
    "document-processing": CapabilityCategory.DOCUMENT_PROCESSING,
    "pdf-tools": CapabilityCategory.DOCUMENT_PROCESSING,
    "ocr": CapabilityCategory.DOCUMENT_PROCESSING,
    "document-generation": CapabilityCategory.DOCUMENT_GENERATION,
    "writing-assistants": CapabilityCategory.DOCUMENT_GENERATION,
    "presentation-tools": CapabilityCategory.PRESENTATION_GENERATION,
    "slide-generation": CapabilityCategory.PRESENTATION_GENERATION,
    "spreadsheet-tools": CapabilityCategory.SPREADSHEET_GENERATION,
    "data-tools": CapabilityCategory.DATA_ANALYSIS,
    "data-analysis": CapabilityCategory.DATA_ANALYSIS,
    "visualization": CapabilityCategory.DATA_ANALYSIS,
    "business-intelligence": CapabilityCategory.DATA_ANALYSIS,
    "web-automation": CapabilityCategory.WEB_AUTOMATION,
    "scraping": CapabilityCategory.WEB_AUTOMATION,
    "browser-automation": CapabilityCategory.BROWSER_AUTOMATION,
    "workflow-automation": CapabilityCategory.WORKFLOW_AUTOMATION,
    "integration-platforms": CapabilityCategory.WORKFLOW_AUTOMATION,
    "education": CapabilityCategory.EDUCATION,
    "learning": CapabilityCategory.EDUCATION,
    "tutoring": CapabilityCategory.EDUCATION,
    "translation": CapabilityCategory.TRANSLATION,
    "localization": CapabilityCategory.TRANSLATION,
    "business-tools": CapabilityCategory.BUSINESS,
    "productivity": CapabilityCategory.BUSINESS,
    "marketing": CapabilityCategory.BUSINESS,
}


@dataclass
class CapabilityInfo:
    """Metadata for a capability category."""
    category: CapabilityCategory
    label: str
    icon: str
    description: str
    taaft_keywords: list[str] = field(default_factory=list)
    zeus_adapter: str | None = None  # Name of ZEUS plugin/adapter if available


CAPABILITY_REGISTRY: dict[CapabilityCategory, CapabilityInfo] = {
    CapabilityCategory.IMAGE_GENERATION: CapabilityInfo(
        category=CapabilityCategory.IMAGE_GENERATION,
        label="Image Generation",
        icon="🎨",
        description="Generate images from text prompts",
        taaft_keywords=["image-generation", "generative-art", "design-tools"],
        zeus_adapter="image_generation",
    ),
    CapabilityCategory.IMAGE_EDITING: CapabilityInfo(
        category=CapabilityCategory.IMAGE_EDITING,
        label="Image Editing",
        icon="✂️",
        description="Edit, enhance, or transform existing images",
        taaft_keywords=["image-editing", "photo-editing", "background-removal"],
        zeus_adapter=None,
    ),
    CapabilityCategory.VIDEO_GENERATION: CapabilityInfo(
        category=CapabilityCategory.VIDEO_GENERATION,
        label="Video Generation",
        icon="🎬",
        description="Generate videos from text or images",
        taaft_keywords=["video-generation", "text-to-video", "animation"],
        zeus_adapter=None,
    ),
    CapabilityCategory.VIDEO_EDITING: CapabilityInfo(
        category=CapabilityCategory.VIDEO_EDITING,
        label="Video Editing",
        icon="🎞️",
        description="Edit, trim, or enhance videos",
        taaft_keywords=["video-editing", "video-tools"],
        zeus_adapter=None,
    ),
    CapabilityCategory.CODING: CapabilityInfo(
        category=CapabilityCategory.CODING,
        label="Coding & Development",
        icon="💻",
        description="Code generation, debugging, and development assistance",
        taaft_keywords=["coding-assistants", "developer-tools", "code-generation"],
        zeus_adapter="code_assistant",
    ),
    CapabilityCategory.RESEARCH: CapabilityInfo(
        category=CapabilityCategory.RESEARCH,
        label="Research & Search",
        icon="🔍",
        description="Information retrieval, fact-checking, and deep research",
        taaft_keywords=["research", "search-engines", "academic-tools"],
        zeus_adapter="web_search",
    ),
    CapabilityCategory.CHAT: CapabilityInfo(
        category=CapabilityCategory.CHAT,
        label="Chat & Conversation",
        icon="💬",
        description="Conversational AI assistants",
        taaft_keywords=["chatbots", "conversational-ai"],
        zeus_adapter=None,
    ),
    CapabilityCategory.REASONING: CapabilityInfo(
        category=CapabilityCategory.REASONING,
        label="Reasoning & Logic",
        icon="🧠",
        description="Logical reasoning, math, and problem solving",
        taaft_keywords=["reasoning", "math-ai"],
        zeus_adapter=None,
    ),
    CapabilityCategory.SPEECH_TO_TEXT: CapabilityInfo(
        category=CapabilityCategory.SPEECH_TO_TEXT,
        label="Speech to Text",
        icon="🎙️",
        description="Transcribe audio to text",
        taaft_keywords=["speech-to-text", "transcription", "voice-recognition"],
        zeus_adapter="stt",
    ),
    CapabilityCategory.TEXT_TO_SPEECH: CapabilityInfo(
        category=CapabilityCategory.TEXT_TO_SPEECH,
        label="Text to Speech",
        icon="🔊",
        description="Convert text to natural-sounding speech",
        taaft_keywords=["text-to-speech", "voice-synthesis", "tts"],
        zeus_adapter="tts",
    ),
    CapabilityCategory.AUDIO_GENERATION: CapabilityInfo(
        category=CapabilityCategory.AUDIO_GENERATION,
        label="Audio Generation",
        icon="🎵",
        description="Generate sound effects, voice, or audio",
        taaft_keywords=["audio-generation", "sound-design"],
        zeus_adapter=None,
    ),
    CapabilityCategory.MUSIC_GENERATION: CapabilityInfo(
        category=CapabilityCategory.MUSIC_GENERATION,
        label="Music Generation",
        icon="🎶",
        description="Compose or generate music",
        taaft_keywords=["music-generation", "audio-tools"],
        zeus_adapter=None,
    ),
    CapabilityCategory.DOCUMENT_PROCESSING: CapabilityInfo(
        category=CapabilityCategory.DOCUMENT_PROCESSING,
        label="Document Processing",
        icon="📄",
        description="Extract, parse, or analyze documents",
        taaft_keywords=["document-processing", "pdf-tools", "ocr"],
        zeus_adapter="documents",
    ),
    CapabilityCategory.DOCUMENT_GENERATION: CapabilityInfo(
        category=CapabilityCategory.DOCUMENT_GENERATION,
        label="Document Generation",
        icon="📝",
        description="Create documents, reports, contracts",
        taaft_keywords=["document-generation", "writing-assistants"],
        zeus_adapter="documents",
    ),
    CapabilityCategory.PRESENTATION_GENERATION: CapabilityInfo(
        category=CapabilityCategory.PRESENTATION_GENERATION,
        label="Presentation Generation",
        icon="📊",
        description="Create slides and presentations",
        taaft_keywords=["presentation-tools", "slide-generation"],
        zeus_adapter="documents",
    ),
    CapabilityCategory.SPREADSHEET_GENERATION: CapabilityInfo(
        category=CapabilityCategory.SPREADSHEET_GENERATION,
        label="Spreadsheet Generation",
        icon="📈",
        description="Create spreadsheets and data tables",
        taaft_keywords=["spreadsheet-tools", "data-tools"],
        zeus_adapter="documents",
    ),
    CapabilityCategory.DATA_ANALYSIS: CapabilityInfo(
        category=CapabilityCategory.DATA_ANALYSIS,
        label="Data Analysis & Visualization",
        icon="📉",
        description="Analyze data, create charts and dashboards",
        taaft_keywords=["data-analysis", "visualization", "business-intelligence"],
        zeus_adapter=None,
    ),
    CapabilityCategory.WEB_AUTOMATION: CapabilityInfo(
        category=CapabilityCategory.WEB_AUTOMATION,
        label="Web Automation",
        icon="🌐",
        description="Automate web tasks, scraping, form filling",
        taaft_keywords=["web-automation", "scraping", "browser-automation"],
        zeus_adapter="browser",
    ),
    CapabilityCategory.BROWSER_AUTOMATION: CapabilityInfo(
        category=CapabilityCategory.BROWSER_AUTOMATION,
        label="Browser Automation",
        icon="🖥️",
        description="Programmatic browser control",
        taaft_keywords=["browser-automation", "web-automation"],
        zeus_adapter="browser",
    ),
    CapabilityCategory.WORKFLOW_AUTOMATION: CapabilityInfo(
        category=CapabilityCategory.WORKFLOW_AUTOMATION,
        label="Workflow Automation",
        icon="⚙️",
        description="Automate multi-step workflows and integrations",
        taaft_keywords=["workflow-automation", "integration-platforms"],
        zeus_adapter=None,
    ),
    CapabilityCategory.EDUCATION: CapabilityInfo(
        category=CapabilityCategory.EDUCATION,
        label="Education & Tutoring",
        icon="🎓",
        description="Learning assistance, tutoring, courses",
        taaft_keywords=["education", "learning", "tutoring"],
        zeus_adapter=None,
    ),
    CapabilityCategory.TRANSLATION: CapabilityInfo(
        category=CapabilityCategory.TRANSLATION,
        label="Translation & Localization",
        icon="🌍",
        description="Translate text and localize content",
        taaft_keywords=["translation", "localization"],
        zeus_adapter=None,
    ),
    CapabilityCategory.BUSINESS: CapabilityInfo(
        category=CapabilityCategory.BUSINESS,
        label="Business & Productivity",
        icon="💼",
        description="Business tools, CRM, marketing, productivity",
        taaft_keywords=["business-tools", "productivity", "marketing"],
        zeus_adapter=None,
    ),
    CapabilityCategory.OTHER: CapabilityInfo(
        category=CapabilityCategory.OTHER,
        label="Other",
        icon="📦",
        description="Other AI capabilities",
        taaft_keywords=[],
        zeus_adapter=None,
    ),
}


class CapabilityRegistry:
    """Registry for capability classification and mapping."""

    def __init__(self):
        self._registry = CAPABILITY_REGISTRY

    def get_info(self, category: CapabilityCategory) -> CapabilityInfo:
        return self._registry.get(category, CAPABILITY_REGISTRY[CapabilityCategory.OTHER])

    def get_label(self, category: CapabilityCategory) -> str:
        return CATEGORY_LABELS.get(category, category.value)

    def get_icon(self, category: CapabilityCategory) -> str:
        return CATEGORY_ICONS.get(category, "📦")

    def get_zeus_adapter(self, category: CapabilityCategory) -> str | None:
        return self._registry.get(category, CAPABILITY_REGISTRY[CapabilityCategory.OTHER]).zeus_adapter

    def map_taaft_category(self, taaft_category: str) -> CapabilityCategory:
        """Map TAAFT category slug to our capability."""
        return TAAFT_TO_CAPABILITY.get(taaft_category.lower(), CapabilityCategory.OTHER)

    def map_taaft_categories(self, categories: list[str]) -> list[CapabilityCategory]:
        """Map multiple TAAFT categories, deduplicated."""
        result = []
        seen = set()
        for cat in categories:
            mapped = self.map_taaft_category(cat)
            if mapped not in seen:
                seen.add(mapped)
                result.append(mapped)
        return result

    def all_categories(self) -> list[CapabilityCategory]:
        return list(CapabilityCategory)

    def get_by_adapter(self, adapter_name: str) -> list[CapabilityCategory]:
        """Get capabilities served by a ZEUS adapter."""
        return [
            cat for cat, info in self._registry.items()
            if info.zeus_adapter == adapter_name
        ]


# Singleton
_registry: CapabilityRegistry | None = None


def get_capability_registry() -> CapabilityRegistry:
    global _registry
    if _registry is None:
        _registry = CapabilityRegistry()
    return _registry
