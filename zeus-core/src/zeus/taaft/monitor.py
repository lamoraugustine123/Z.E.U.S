"""Provider Monitor — scheduled re-verification and change detection."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from zeus.config import get_settings
from zeus.taaft.verifier import ProviderVerifier
from zeus.taaft.models import (
    DiscoveredTool,
    ProviderVerification,
    VerificationResult,
)

logger = logging.getLogger("zeus.taaft.monitor")


@dataclass
class MonitorConfig:
    """Configuration for provider monitoring."""
    enabled: bool = False
    reverify_interval_days: int = 7
    new_tools_interval_hours: int = 24
    max_credits_per_run: int = 50
    max_concurrent_verifications: int = 3
    pause_on_credit_low: int = 10
    notify_on_changes: bool = True


@dataclass
class MonitoringStats:
    """Statistics for monitoring dashboard."""
    last_reverify: datetime | None = None
    last_new_tools: datetime | None = None
    providers_monitored: int = 0
    providers_needing_reverify: int = 0
    changes_detected: int = 0
    credits_used_today: int = 0
    errors: list[str] = None


class ProviderMonitor:
    """Handles scheduled re-verification and new tool discovery."""

    def __init__(self, config: MonitorConfig | None = None):
        self._config = config or MonitorConfig()
        self._settings = get_settings()
        self._verifier = ProviderVerifier()
        self._running = False
        self._tasks: list[asyncio.Task] = []
        self._stats = MonitoringStats()

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self) -> None:
        """Start monitoring tasks."""
        if self._running:
            return
        if not self._config.enabled:
            logger.info("Provider monitoring is disabled")
            return

        self._running = True
        logger.info("Starting provider monitor")

        # Schedule periodic tasks
        reverify_task = asyncio.create_task(self._reverify_loop())
        new_tools_task = asyncio.create_task(self._new_tools_loop())
        self._tasks = [reverify_task, new_tools_task]

    async def stop(self) -> None:
        """Stop monitoring tasks."""
        self._running = False
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        await self._verifier.close()
        logger.info("Provider monitor stopped")

    async def _reverify_loop(self) -> None:
        """Periodic re-verification of existing providers."""
        while self._running:
            try:
                await asyncio.sleep(self._config.reverify_interval_days * 86400)
                if not self._running:
                    break
                await self.reverify_providers()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Re-verification loop error: %s", e)
                self._stats.errors = self._stats.errors or []
                self._stats.errors.append(f"Reverify: {e}")

    async def _new_tools_loop(self) -> None:
        """Periodic discovery of new tools."""
        while self._running:
            try:
                await asyncio.sleep(self._config.new_tools_interval_hours * 3600)
                if not self._running:
                    break
                await self.discover_new_tools()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("New tools loop error: %s", e)
                self._stats.errors = self._stats.errors or []
                self._stats.errors.append(f"New tools: {e}")

    async def reverify_providers(self, tool_ids: list[str] | None = None) -> dict[str, Any]:
        """Re-verify providers that are due for re-check."""
        # In a real implementation, this would query the database for tools
        # needing re-verification based on last_verified_at and next_verification_due
        logger.info("Running scheduled re-verification")
        self._stats.last_reverify = datetime.utcnow()
        return {"reverified": 0, "changes": 0, "errors": 0}

    async def discover_new_tools(self, categories: list[str] | None = None) -> dict[str, Any]:
        """Discover newly listed tools via TAAFT 'today' endpoint."""
        from zeus.taaft.client import get_reef_client
        from zeus.taaft.discovery import UniversalDiscoveryEngine

        if not self._config.enabled:
            return {"discovered": 0, "error": "Monitoring disabled"}

        client = get_reef_client()
        if not client.is_configured:
            return {"discovered": 0, "error": "ReefAPI not configured"}

        # Check credit budget
        credits = await client.check_credits()
        if credits.remaining is not None and credits.remaining < self._config.pause_on_credit_low:
            return {"discovered": 0, "error": "Insufficient credits"}

        engine = UniversalDiscoveryEngine(client)

        try:
            tools = await client.get_today(page_size=20)
            self._stats.last_new_tools = datetime.utcnow()
            return {"discovered": len(tools), "tools": [t.slug for t in tools]}
        except Exception as e:
            logger.error("New tool discovery failed: %s", e)
            return {"discovered": 0, "error": str(e)}

    async def verify_tool(self, tool: DiscoveredTool, force: bool = False) -> list[ProviderVerification]:
        """Verify a single tool (can be called on-demand)."""
        return await self._verifier.verify_tool(tool, force=force)

    def get_stats(self) -> MonitoringStats:
        return self._stats

    def get_config(self) -> MonitorConfig:
        return self._config

    def update_config(self, **kwargs: Any) -> MonitorConfig:
        for key, value in kwargs.items():
            if hasattr(self._config, key):
                setattr(self._config, key, value)
        return self._config


_monitor: ProviderMonitor | None = None


def get_provider_monitor() -> ProviderMonitor:
    global _monitor
    if _monitor is None:
        settings = get_settings()
        config = MonitorConfig(
            enabled=getattr(settings, "taaft_monitor_enabled", False),
            reverify_interval_days=getattr(settings, "taaft_reverify_interval_days", 7),
            new_tools_interval_hours=getattr(settings, "taaft_new_tools_interval_hours", 24),
            max_credits_per_run=getattr(settings, "taaft_max_credits_per_run", 50),
        )
        _monitor = ProviderMonitor(config)
    return _monitor


async def close_provider_monitor() -> None:
    global _monitor
    if _monitor is not None:
        await _monitor.stop()
        _monitor = None
