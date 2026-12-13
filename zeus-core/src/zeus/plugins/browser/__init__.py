"""Browser automation plugin using browser-use."""

from __future__ import annotations

import logging
from typing import Any

from zeus.plugins.base import Tool, ZeusPlugin

logger = logging.getLogger("zeus.plugins.browser")


class BrowserPlugin(ZeusPlugin):
    name = "browser"
    version = "0.1.0"
    description = "Browser automation using browser-use (local Chromium)"
    capabilities: list[str] = ["browser.run"]

    def __init__(self, config: dict[str, Any] | None = None):
        super().__init__(config)
        self._llm = None
        self._llm_key = None

    def _get_llm(self):
        """Get the LLM instance for browser-use, following the active selection."""
        from zeus.llm.router import get_active_selection

        provider, model = get_active_selection()
        key = (provider, model)
        if self._llm is not None and self._llm_key == key:
            return self._llm
        try:
            from browser_use.llm import ChatOpenAI
            from zeus.config import get_settings

            settings = get_settings()
            if provider == "openrouter" and model:
                import os
                self._llm = ChatOpenAI(
                    model=model,
                    base_url="https://openrouter.ai/api/v1",
                    api_key=settings.cloud.openrouter_api_key or "",
                )
            elif provider == "groq" and model:
                self._llm = ChatOpenAI(
                    model=model,
                    base_url="https://api.groq.com/openai/v1",
                    api_key=settings.cloud.groq_api_key or "",
                )
            else:
                m = model or settings.ollama.model
                self._llm = ChatOpenAI(
                    model=m,
                    base_url=f"{settings.ollama.host.rstrip('/')}/v1",
                    api_key="ollama",
                )
            self._llm_key = key
        except Exception as exc:
            logger.error("browser.plugin.llm_init_failed error=%s", str(exc))
            raise
        return self._llm

    def get_tools(self) -> list[Tool]:
        return [
            Tool(
                name="browser.run",
                description=(
                    "Run a browser agent to complete web tasks — form filling, data extraction, "
                    "navigation, multi-step flows, JS-heavy sites, logins, etc. "
                    "Provide a clear task description with start URL and expected output format. "
                    "Uses local Chromium (headless by default). "
                    "Prefer web.search for simple queries; use browser.run for interactive tasks."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "task": {
                            "type": "string",
                            "description": "Task description (e.g., 'Open https://example.com and return the page title')",
                        },
                        "max_steps": {
                            "type": "integer",
                            "description": "Maximum agent steps (default: 10)",
                            "default": 10,
                        },
                        "timeout": {
                            "type": "integer",
                            "description": "Timeout in seconds (default: 180)",
                            "default": 180,
                        },
                    },
                    "required": ["task"],
                    "additionalProperties": False,
                },
                capability="browser.run",
                handler=self._run_browser,
            ),
        ]

    async def _run_browser(self, task: str, max_steps: int = 10, timeout: int = 180) -> dict[str, Any]:
        """Run the browser-use agent to complete a web task."""
        from zeus.utils.security import get_permission_manager

        # Ensure parameters are proper types (LLM may pass as strings)
        try:
            max_steps = int(max_steps)
        except (ValueError, TypeError):
            max_steps = 10
        try:
            timeout = int(timeout)
        except (ValueError, TypeError):
            timeout = 180

        if max_steps < 1:
            max_steps = 10
        if timeout < 30:
            timeout = 180

        pm = get_permission_manager()
        if not pm.check("browser.run"):
            if pm.needs_prompt("browser.run"):
                return {"error": "Permission required: browser.run", "needs_prompt": True, "capability": "browser.run"}
            return {"error": "Permission denied: browser.run"}

        try:
            from browser_use import Agent, Browser
        except ImportError as exc:
            logger.error("browser.plugin.import_failed error=%s", str(exc))
            return {"error": f"browser-use not installed: {exc}"}

        llm = self._get_llm()
        browser = Browser("chromium")

        try:
            async with Agent(
                task=task,
                llm=llm,
                browser=browser,
            ) as agent:
                result = await agent.run(max_steps=max_steps, timeout=timeout)

                return {
                    "result": result.final_result(),
                    "status": result.status,
                    "cost_usd": result.cost_usd,
                    "is_successful": result.is_successful(),
                    "error": result.error,
                    "partial": result.partial,
                }
        except Exception as exc:
            logger.error("browser.plugin.run_failed error=%s", str(exc))
            return {"error": str(exc)}