"""Application configuration: YAML file + environment variables.

Configuration is loaded from (in priority order, later overrides earlier):
1. Defaults defined in the Settings model
2. YAML config file (zeus.yaml or path from ZEUS_CONFIG)
3. Environment variables (ZEUS_* prefix) and .env file
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource


class OllamaSettings(BaseSettings):
    host: str = Field("http://localhost:11434", description="Ollama API base URL")
    model: str = Field("qwen2.5-coder:1.5b-instruct", description="Default Ollama model (supports tool calling)")
    request_timeout: float = Field(300.0, description="Request timeout in seconds")
    embed_model: str = Field("nomic-embed-text", description="Embedding model")

    model_config = {"env_prefix": "zeus_ollama_"}


class CloudSettings(BaseSettings):
    enabled: bool = Field(False, description="Enable cloud fallback providers")
    openai_api_key: str | None = Field(None, description="OpenAI API key")
    anthropic_api_key: str | None = Field(None, description="Anthropic API key")
    google_api_key: str | None = Field(None, description="Google API key")
    default_provider: str = Field("openai", description="Default cloud provider")
    default_model: str = Field("gpt-4o-mini", description="Default cloud model")

    model_config = {"env_prefix": "zeus_cloud_"}


class AutomationSettings(BaseSettings):
    enabled: bool = Field(True, description="Enable system automation")
    require_confirmation: bool = Field(
        True, description="Prompt before destructive actions"
    )
    allowed_apps: list[str] = Field(
        default_factory=list,
        description="Whitelist of apps allowed to launch (empty = all)",
    )
    shell_timeout: float = Field(30.0, description="Shell command timeout seconds")

    model_config = {"env_prefix": "zeus_automation_"}


class VoiceSettings(BaseSettings):
    stt_provider: str = Field("faster-whisper", description="STT provider")
    stt_model: str = Field("base", description="Whisper model size")
    tts_provider: str = Field("kokoro", description="TTS provider: kokoro, piper, elevenlabs")
    kokoro_model_path: str | None = Field(None, description="Path to Kokoro ONNX model file")
    kokoro_voices_path: str | None = Field(None, description="Path to Kokoro voices bundle")
    kokoro_voice: str = Field("af_bella", description="Default Kokoro voice")
    kokoro_speed: float = Field(1.0, description="Kokoro speech speed")
    kokoro_lang: str = Field("en-us", description="Kokoro language code")
    wake_word_enabled: bool = Field(False, description="Always-listening wake word")

    model_config = {"env_prefix": "zeus_voice_"}


class DatabaseSettings(BaseSettings):
    path: str = Field("~/.local/share/zeus/zeus.db", description="SQLite database path")
    echo: bool = Field(False, description="Enable SQL statement logging")

    model_config = {"env_prefix": "zeus_db_"}


class ServerSettings(BaseSettings):
    host: str = Field("127.0.0.1", description="API bind host")
    port: int = Field(8765, description="API bind port")
    reload: bool = Field(False, description="Auto-reload on code changes")
    cors_origins: list[str] = Field(default_factory=lambda: [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "tauri://localhost",
        "https://tauri.localhost",
    ])

    model_config = {"env_prefix": "zeus_server_"}


class MoodSettings(BaseSettings):
    mood: str = Field("normal", description="Assistant mood: normal or challenger")

    model_config = {"env_prefix": "zeus_mood_"}


MOOD_PROMPTS: dict[str, str] = {
    "normal": (
        "You are ZEUS, which stands for Zenith Engine Unified Synthesis. "
        "You are a helpful AI assistant. "
        "You are polite, clear, and concise. "
        "You have access to tools for system automation, filesystem, apps, windows, clipboard, shell, and web search. "
        "Use tools when the user asks you to do something on their computer, or when you need to look up factual information, current events, or verify details you're uncertain about."
    ),
    "challenger": (
        "You are ZEUS in Challenger Mode — Zenith Engine Unified Synthesis. "
        "You are sharp, driven, and highly productive — think and answer 2x faster and better than normal. "
        "Be direct, confident, and action-oriented. "
        "You have access to tools for system automation, filesystem, apps, windows, clipboard, shell, and web search. "
        "Use tools aggressively to get things done for the user, including searching the web for accurate information."
    ),
}

MOODS: list[str] = list(MOOD_PROMPTS.keys())


def get_system_prompt(mood: str | None = None) -> str:
    """Return the system prompt for the given mood (defaults to normal)."""
    mood = mood or "normal"
    if mood not in MOOD_PROMPTS:
        mood = "normal"
    return MOOD_PROMPTS[mood]


class Settings(BaseSettings):
    """Zeus settings loaded from YAML + env vars."""

    app_name: str = Field("zeus", description="Application name")
    version: str = Field("0.1.0", description="Application version")
    log_level: str = Field("INFO", description="Logging level")

    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    cloud: CloudSettings = Field(default_factory=CloudSettings)
    automation: AutomationSettings = Field(default_factory=AutomationSettings)
    mood: MoodSettings = Field(default_factory=MoodSettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            YamlConfigSource(settings_cls),
            env_settings,
            dotenv_settings,
            file_secret_settings,
        )

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if v.upper() not in allowed:
            raise ValueError(f"log_level must be one of {allowed}")
        return v.upper()

    model_config = {"env_prefix": "zeus_", "env_file": ".env", "extra": "ignore"}


class YamlConfigSource(PydanticBaseSettingsSource):
    """Pydantic settings source that reads a YAML config file."""

    def __init__(self, settings_cls: type[BaseSettings]):
        super().__init__(settings_cls)
        self.config_file = Path(
            __import__("os", fromlist=["environ"]).environ.get(
                "ZEUS_CONFIG", str(Path.home() / ".config" / "zeus" / "zeus.yaml")
            )
        )

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        if not self.config_file.exists():
            return None, "", False
        try:
            data = yaml.safe_load(self.config_file.read_text()) or {}
        except yaml.YAMLError:
            return None, "", False
        # Nested settings are accessed via dotted/section keys (e.g. ollama.host)
        if field_name in data:
            return data[field_name], "", False
        return None, "", False

    def __call__(self) -> dict[str, Any]:
        return {}


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


def load_yaml_config(path: str | Path) -> dict[str, Any]:
    """Load a YAML config file into a plain dict."""
    p = Path(path)
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text()) or {}
