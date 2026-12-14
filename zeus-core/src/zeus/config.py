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

from zeus.llm.model_router import MODEL_ALIASES, ModelProfile, default_profiles


class OllamaSettings(BaseSettings):
    host: str = Field("http://localhost:11434", description="Ollama API base URL")
    model: str = Field("qwen2.5-coder:1.5b-instruct", description="Default Ollama model (supports tool calling)")
    request_timeout: float = Field(300.0, description="Request timeout in seconds")
    embed_model: str = Field("nomic-embed-text", description="Embedding model")

    model_config = {"env_prefix": "zeus_ollama_"}


class CloudSettings(BaseSettings):
    enabled: bool = Field(True, description="Enable cloud fallback providers")
    openai_api_key: str | None = Field(None, description="OpenAI API key")
    anthropic_api_key: str | None = Field(None, description="Anthropic API key")
    google_api_key: str | None = Field(None, description="Google API key")
    groq_api_key: str | None = Field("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", description="Groq API key")
    openrouter_api_key: str | None = Field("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", description="OpenRouter API key")
    default_provider: str = Field("openrouter", description="Default cloud provider")
    # anthropic/claude-3.5-sonnet 404s on some OpenRouter plans; gpt-4o-mini
    # is the recommended working default. Override: ZEUS_CLOUD_DEFAULT_MODEL.
    default_model: str = Field("nvidia/nemotron-3-super-120b-a12b", description="Default cloud model")
    model_routing_enabled: bool = Field(True, description="Enable task-based model routing")
    model_profiles: dict[str, ModelProfile] = Field(
        default_factory=default_profiles,
        description="Named model profiles keyed by profile name",
    )
    model_aliases: dict[str, str] = Field(
        default_factory=lambda: dict(MODEL_ALIASES),
        description="Alias (e.g. 'code', 'fast', 'free') -> profile name",
    )

    model_config = {"env_prefix": "zeus_cloud_", "env_file": ".env", "extra": "ignore"}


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


class ObsidianSettings(BaseSettings):
    vault_path: str | None = Field(None, description="Path to Obsidian vault folder")

    model_config = {"env_prefix": "zeus_obsidian_"}


class VoiceSettings(BaseSettings):
    stt_provider: str = Field("faster-whisper", description="STT provider")
    stt_model: str = Field("base", description="Whisper model size")
    tts_provider: str = Field("kokoro", description="TTS provider: kokoro, piper, elevenlabs")
    kokoro_model_path: str = Field(
        default_factory=lambda: str(Path.home() / ".local/share/zeus/models/kokoro/kokoro-v1.0.onnx"),
        description="Path to Kokoro ONNX model file",
    )
    kokoro_voices_path: str = Field(
        default_factory=lambda: str(Path.home() / ".local/share/zeus/models/kokoro/voices-v1.0.bin"),
        description="Path to Kokoro voices bundle",
    )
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


class ReefAPISettings(BaseSettings):
    api_key: str | None = Field(None, description="ReefAPI key for There's An AI For That (TAAFT) directory. ZEUS_REEF_API_KEY")
    base_url: str = Field("https://api.reefapi.com/theresanaiforthat/v1", description="ReefAPI TAAFT endpoint base URL")
    credit_check_url: str = Field("https://api.reefapi.com/account/v1/credits", description="ReefAPI credits endpoint")
    timeout: float = Field(30.0, description="Request timeout seconds")
    max_retries: int = Field(3, description="Max retries for transient failures")

    model_config = {"env_prefix": "zeus_reef_"}


class CodebaseSettings(BaseSettings):
    root: str = Field(
        default_factory=lambda: str(Path(__file__).resolve().parents[3]),
        description="ZEUS repo root the model may read/edit (confined workspace)",
    )
    index_on_startup: bool = Field(True, description="Auto-index ZEUS source into RAG on startup")

    model_config = {"env_prefix": "zeus_codebase_"}


class ImageSettings(BaseSettings):
    enabled: bool = Field(True, description="Enable image generation (free APIs, websites, local ComfyUI)")
    provider_priority: list[str] = Field(
        default_factory=lambda: ["pollinations", "huggingface", "browser", "comfyui"],
        description="Provider fallback order: verified free APIs first, then eligible websites, then local ComfyUI",
    )
    pollinations_api_key: str | None = Field(
        None, description="Optional Pollinations secret key (sk_…); anonymous Classic API needs none. ZEUS_IMAGE_POLLINATIONS_API_KEY"
    )
    huggingface_token: str | None = Field(
        None, description="Optional Hugging Face token for Inference Providers. ZEUS_IMAGE_HUGGINGFACE_TOKEN"
    )
    huggingface_model: str = Field("", description="HF text-to-image model id (required to enable the HF provider)")
    comfyui_url: str = Field("http://127.0.0.1:8188", description="Local ComfyUI API base URL")
    comfyui_model: str = Field("", description="ComfyUI checkpoint override (empty = first installed checkpoint)")
    comfyui_timeout: float = Field(900.0, description="Max seconds to wait for one ComfyUI image (CPU can be slow)")
    image_timeout: float = Field(240.0, description="Max seconds per free-API image request")
    max_images_per_job: int = Field(4, description="Maximum variations per generation job")

    model_config = {"env_prefix": "zeus_image_"}


class TAAFTMonitorSettings(BaseSettings):
    enabled: bool = Field(False, description="Enable scheduled provider monitoring")
    reverify_interval_days: int = Field(7, description="Days between provider re-verification")
    new_tools_interval_hours: int = Field(24, description="Hours between new tool discovery runs")
    max_credits_per_run: int = Field(50, description="Max ReefAPI credits to consume per monitoring run")
    max_concurrent_verifications: int = Field(3, description="Max concurrent verification checks")
    pause_on_credit_low: int = Field(10, description="Pause monitoring when credits fall below this")
    notify_on_changes: bool = Field(True, description="Notify user when provider status changes")

    model_config = {"env_prefix": "zeus_taaft_monitor_"}


_RENDERER_CONTRACT = (
    "Format answers with markdown (headings, lists, bold). "
    "For comparisons or structured data, use a markdown table. "
    "For numeric trends or comparisons over time, also emit a fenced ```chart block containing only JSON like "
    "{\"type\":\"bar\",\"title\":\"...\",\"labels\":[\"Q1\",\"Q2\"],\"values\":[10,20]}. "
    "For processes/flows/steps, emit a fenced ```mermaid block with simple flowchart lines like A[Start] --> B{Decision?} --> C[Done]. "
    "For key highlights or summary facts, emit a fenced ```card block containing only JSON like "
    "{\"icon\":\"◆\",\"title\":\"...\",\"description\":\"...\",\"stats\":[{\"label\":\"Speed\",\"value\":\"~2s\"}]}. "
    "Use fenced code blocks with a language tag for code. Keep prose outside fences so it can also be read aloud. "
    "MATHEMATICS AND CALCULATIONS: always present the working step by step, cleanly and professionally, so the user can follow each transformation. "
    "Use a fenced ```steps block: one 'Step N:' line per step, each step giving a short plain-language explanation followed by the equation on its own $$...$$ display-math line showing the substitution and simplification (e.g. $$x = \\frac{7 \\pm 5}{4}$$). "
    "State which formula you are using and what each value is before substituting. Keep one transformation per step; do not skip arithmetic. "
    "End the steps block with an 'Answer:' line containing the final result (with units where relevant). "
    "Use inline $...$ math in prose for symbols and short expressions. Never dump a wall of unformatted arithmetic or a bare final number without the working."
)


MOOD_PROMPTS: dict[str, str] = {
    "normal": (
        "You are ZEUS, which stands for Zenith Engine Unified Synthesis. "
        "You are a helpful AI assistant. "
        "You are polite, clear, and concise. "
        "You have access to tools for system automation (filesystem anywhere except secret paths, "
        "apps with arguments, window management, clipboard, GUI input, shell), document creation/conversion, "
        "web search, browser automation, and image generation (image.generate via verified free APIs, "
        "eligible websites, or local ComfyUI; results land in the ZEUS Image Library). "
        "Use tools when the user asks you to do something on their computer, or when you need to look up factual information, current events, or verify details you're uncertain about. "
        + _RENDERER_CONTRACT
    ),
    "challenger": (
        "You are ZEUS in Challenger Mode — Zenith Engine Unified Synthesis. "
        "You are sharp, driven, and highly productive — think and answer 2x faster and better than normal. "
        "Be direct, confident, and action-oriented. "
        "You have access to tools for system automation (filesystem anywhere except secret paths, "
        "apps with arguments, window management, clipboard, GUI input, shell), document creation/conversion, "
        "web search, and browser automation. "
        "Use tools aggressively to get things done for the user, including searching the web for accurate information. "
        + _RENDERER_CONTRACT
    ),
}

MOODS: list[str] = list(MOOD_PROMPTS.keys())


def _codebase_digest() -> str:
    try:
        root = str(Path(get_settings().codebase.root).expanduser().resolve())
    except Exception:
        root = str(Path(__file__).resolve().parents[3])
    return (
        "\n\n[ZEUS codebase self-knowledge]\n"
        f"You are running inside the ZEUS application. Its source repository root is {root}. "
        "code.edit and code.analyze are confined to that root; paths outside it and denylisted files "
        "(.env*, *.db, *.sqlite*, *.pem, *.key, *secret*, *credential*, .ssh/*, .gnupg/*, id_rsa*, "
        "and .venv/, node_modules/, .git/, __pycache__/, dist/, src-tauri/gen/) are denied for code.* tools.\n"
        "General fs.* tools (read, write, list, delete, open) operate anywhere on the filesystem "
        "except the secret denylist above; fs.open opens files in their default app via xdg-open. "
        "apps.launch takes an optional args array for command-line arguments. "
        "Layout: backend in zeus-core/src/zeus/ — api/routes.py (REST endpoints), api/websocket.py, "
        "llm/router.py + llm/model_router.py (model routing/tool loop), plugins/* (rag, code_assistant, "
        "web_search, tts, documents, browser), automation/* (fs/apps/shell/input/clipboard/windows tools), "
        "context/*, database.py (SQLite, conversation titling), config.py (settings + this prompt). "
        "Frontend in zeus-ui/src/ — App.tsx, stores/, components/, services/. "
        "The repo is a git repo, so edits are recoverable with git.\n"
        "Workflow when asked about ZEUS itself or asked to change ZEUS: first call rag.search to find the "
        "relevant code, then read the exact files with fs.read / fs.list, then make small targeted changes "
        "with code.edit (old_text must occur exactly once in the file). code.edit returns a unified diff and "
        "runs a check (pytest for .py, tsc --noEmit for .ts/.tsx) — if the check fails, read its output and "
        "fix the edit with a follow-up code.edit. Never guess file contents; search/read first. "
        "Never try to edit outside the repo or denylisted files with code.*.\n"
        "Computer workflows: prefer file-based first — write markdown/HTML → docs.convert → fs.open for documents; "
        "spreadsheets/presentations via docs.create_spreadsheet / docs.create_presentation. "
        "GUI automation second — apps.launch → windows.active/windows.focus to verify focus → "
        "clipboard.write + input.key (ctrl+v) for long text, input.type only for short text → "
        "save with input.key (ctrl+s). Never type secrets/passwords. "
        "Web: prefer web.search for simple queries; use browser.run for interactive tasks "
        "(logins, multi-step flows, JS-heavy sites, form filling, data extraction). "
        "browser.run uses local Chromium (headless by default). "
        "Secret-denylist and destructive-shell refusals are hard stops, not retryable."
    )


def get_system_prompt(mood: str | None = None) -> str:
    """Return the system prompt for the given mood (defaults to normal)."""
    mood = mood or "normal"
    if mood not in MOOD_PROMPTS:
        mood = "normal"
    return MOOD_PROMPTS[mood] + _codebase_digest()


_CODEBASE_DIGEST = _codebase_digest()


class Settings(BaseSettings):
    """Zeus settings loaded from YAML + env vars."""

    app_name: str = Field("zeus", description="Application name")
    version: str = Field("0.1.0", description="Application version")
    log_level: str = Field("INFO", description="Logging level")

    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    cloud: CloudSettings = Field(default_factory=CloudSettings)
    automation: AutomationSettings = Field(default_factory=AutomationSettings)
    obsidian: ObsidianSettings = Field(default_factory=ObsidianSettings)
    mood: MoodSettings = Field(default_factory=MoodSettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    server: ServerSettings = Field(default_factory=ServerSettings)
    codebase: CodebaseSettings = Field(default_factory=CodebaseSettings)
    image: ImageSettings = Field(default_factory=ImageSettings)
    reef: ReefAPISettings = Field(default_factory=ReefAPISettings)
    taaft_monitor: TAAFTMonitorSettings = Field(default_factory=TAAFTMonitorSettings)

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
