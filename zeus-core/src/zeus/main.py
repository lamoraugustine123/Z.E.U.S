"""ZEUS service entry point: FastAPI app with WebSocket and lifespan management."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from zeus.api.routes import router as routes_router
from zeus.api.websocket import router as websocket_router
from zeus.automation.plugin import AutomationPlugin
from zeus.context.plugin import ContextPlugin
from zeus.config import get_settings
from zeus.database import get_database
from zeus.plugins.manager import PluginManager
from zeus.plugins.registry import registry
from zeus.plugins.web_search import WebSearchPlugin
from zeus.plugins.rag import RAGPlugin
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
