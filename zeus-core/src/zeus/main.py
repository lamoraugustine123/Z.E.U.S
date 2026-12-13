"""ZEUS service entry point: FastAPI app with WebSocket and lifespan management."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from zeus.api.routes import router as routes_router
from zeus.api.websocket import router as websocket_router
from zeus.api.images import router as images_router
from zeus.api.discovery import router as discovery_router
from zeus.automation.plugin import AutomationPlugin
from zeus.codebase import get_codebase_root
from zeus.context.plugin import ContextPlugin
from zeus.config import get_settings
from zeus.database import get_database
from zeus.plugins.manager import PluginManager
from zeus.plugins.registry import registry
from zeus.plugins.web_search import WebSearchPlugin
from zeus.plugins.tts import TTSPlugin
from zeus.plugins.browser import BrowserPlugin
from zeus.plugins.code_assistant import CodeAssistantPlugin
from zeus.plugins.rag import RAGPlugin
from zeus.plugins.documents import DocumentsPlugin
from zeus.plugins.image_generation import ImageGenerationPlugin
from zeus.plugins.obsidian import ObsidianPlugin
from zeus.utils.logging import configure_logging, get_logger

logger = get_logger("zeus.main")

_app_state: dict[str, Any] = {}
_plugin_manager: PluginManager | None = None


class HealthResponse(BaseModel):
    status: str
    version: str
    ollama: bool


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(level=settings.log_level)
    logger.info("zeus.starting", version=settings.version)
    _app_state["db"] = get_database()

    # Register automation plugin + its tools
    global _plugin_manager
    _plugin_manager = PluginManager()
    automation = AutomationPlugin()
    _plugin_manager.register(automation, enabled=True)
    registry.register_many(automation.get_tools())

    # Register context plugin + its tools
    context = ContextPlugin()
    _plugin_manager.register(context, enabled=True)
    registry.register_many(context.get_tools())

    # Register web search plugin + its tools
    web_search = WebSearchPlugin()
    _plugin_manager.register(web_search, enabled=True)
    registry.register_many(web_search.get_tools())

    # Register RAG plugin + its tools
    rag = RAGPlugin()
    _plugin_manager.register(rag, enabled=True)
    registry.register_many(rag.get_tools())

    # Auto-index the ZEUS repo into RAG in the background (non-blocking:
    # Ollama being down must not prevent startup; digest + fs.read still work).
    if settings.codebase.index_on_startup:
        async def _auto_index() -> None:
            try:
                root = get_codebase_root()
                logger.info("zeus.rag.auto_index_start", root=str(root))
                total_indexed = 0
                for sub in ("zeus-core/src", "zeus-ui/src"):
                    target = root / sub
                    if not target.exists():
                        logger.warning("zeus.rag.auto_index_skip_missing", path=str(target))
                        continue
                    result = await rag._index(str(target), recursive=True)
                    if isinstance(result, dict) and "error" in result:
                        logger.warning("zeus.rag.auto_index_error", path=str(target), error=result["error"])
                        continue
                    total_indexed += int(result.get("indexed", 0)) if isinstance(result, dict) else 0
                    logger.info(
                        "zeus.rag.auto_index_dir_done",
                        path=str(target),
                        indexed=result.get("indexed") if isinstance(result, dict) else None,
                    )
                logger.info("zeus.rag.auto_index_done", indexed=total_indexed)
            except Exception as exc:
                logger.warning("zeus.rag.auto_index_failed", error=str(exc))

        _app_state["rag_index_task"] = asyncio.create_task(_auto_index())

    # Register TTS plugin + its tools
    tts = TTSPlugin()
    _plugin_manager.register(tts, enabled=True)
    registry.register_many(tts.get_tools())

    # Register code assistant plugin + its tools (code.analyze, code.edit)
    code_assistant = CodeAssistantPlugin()
    _plugin_manager.register(code_assistant, enabled=True)
    registry.register_many(code_assistant.get_tools())

    # Register documents plugin + its tools (docs.convert, docs.create_spreadsheet, docs.create_presentation)
    try:
        documents = DocumentsPlugin()
        _plugin_manager.register(documents, enabled=True)
        registry.register_many(documents.get_tools())
    except Exception as exc:
        logger.warning("zeus.plugins.documents_registration_failed", error=str(exc))

    # Register browser plugin + its tools (browser.run)
    try:
        browser = BrowserPlugin()
        _plugin_manager.register(browser, enabled=True)
        registry.register_many(browser.get_tools())
    except Exception as exc:
        logger.warning("zeus.plugins.browser_registration_failed", error=str(exc))

    # Register image generation plugin + its tools (image.generate, image.library_*)
    try:
        image_generation = ImageGenerationPlugin()
        _plugin_manager.register(image_generation, enabled=True)
        registry.register_many(image_generation.get_tools())
    except Exception as exc:
        logger.warning("zeus.plugins.image_generation_registration_failed", error=str(exc))

    # Register Obsidian plugin + its tools
    try:
        obsidian = ObsidianPlugin()
        _plugin_manager.register(obsidian, enabled=True)
        registry.register_many(obsidian.get_tools())
    except Exception as exc:
        logger.warning("zeus.plugins.obsidian_registration_failed", error=str(exc))

    logger.info("zeus.plugins.registered", tools=len(registry.list()))

    yield

    if _plugin_manager:
        _plugin_manager.shutdown_all()
    logger.info("zeus.shutting_down")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ZEUS AI Assistant",
        version=settings.version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.server.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(routes_router)
    app.include_router(websocket_router)
    app.include_router(images_router)
    app.include_router(discovery_router)

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        ollama_ok = await _check_ollama()
        return HealthResponse(
            status="healthy" if ollama_ok else "degraded",
            version=settings.version,
            ollama=ollama_ok,
        )

    return app


async def _check_ollama() -> bool:
    try:
        import httpx

        settings = get_settings()
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.ollama.host.rstrip('/')}/api/tags")
            return resp.status_code == 200
    except Exception:
        return False


app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "zeus.main:app",
        host=settings.server.host,
        port=settings.server.port,
        reload=settings.server.reload,
    )
