"""Tests for browser plugin."""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from zeus.plugins.browser import BrowserPlugin
from zeus.plugins.registry import registry
from zeus.utils.security import CAPABILITIES, HIGH_RISK, CAPABILITY_DESCRIPTIONS


class TestBrowserPlugin:
    """Test browser plugin registration and tool schema."""

    def test_plugin_has_correct_capabilities(self):
        plugin = BrowserPlugin()
        assert plugin.capabilities == ["browser.run"]
        assert "browser.run" in CAPABILITIES

    def test_capability_registered_in_security(self):
        assert "browser.run" in CAPABILITIES
        assert "browser.run" in CAPABILITY_DESCRIPTIONS
        assert "browser.run" in HIGH_RISK
        assert "Run browser automation tasks" in CAPABILITY_DESCRIPTIONS["browser.run"]

    def test_plugin_registers_tool(self):
        plugin = BrowserPlugin()
        tools = plugin.get_tools()
        assert len(tools) == 1
        tool = tools[0]
        assert tool.name == "browser.run"
        assert tool.capability == "browser.run"
        assert tool.handler is not None

    def test_tool_schema_validates_task_parameter(self):
        plugin = BrowserPlugin()
        tools = plugin.get_tools()
        tool = tools[0]

        schema = tool.parameters
        assert schema["type"] == "object"
        assert "task" in schema["properties"]
        assert schema["properties"]["task"]["type"] == "string"
        assert "task" in schema["required"]
        assert "max_steps" in schema["properties"]
        assert schema["properties"]["max_steps"]["type"] == "integer"
        assert "timeout" in schema["properties"]
        assert schema["properties"]["timeout"]["type"] == "integer"

    def test_tool_openai_schema(self):
        plugin = BrowserPlugin()
        tools = plugin.get_tools()
        tool = tools[0]

        openai_schema = tool.to_openai_schema()
        assert openai_schema["type"] == "function"
        assert openai_schema["function"]["name"] == "browser_run"
        assert "task" in openai_schema["function"]["parameters"]["properties"]
        assert openai_schema["function"]["parameters"]["required"] == ["task"]

    @pytest.mark.asyncio
    async def test_handler_permission_denied(self):
        plugin = BrowserPlugin()

        with patch("zeus.utils.security.get_permission_manager") as mock_pm:
            mock_perm = MagicMock()
            mock_perm.check.return_value = False
            mock_perm.needs_prompt.return_value = False
            mock_pm.return_value = mock_perm

            result = await plugin._run_browser("test task")
            assert "error" in result
            assert "Permission denied" in result["error"]

    @pytest.mark.asyncio
    async def test_handler_permission_prompt_needed(self):
        plugin = BrowserPlugin()

        with patch("zeus.utils.security.get_permission_manager") as mock_pm:
            mock_perm = MagicMock()
            mock_perm.check.return_value = False
            mock_perm.needs_prompt.return_value = True
            mock_pm.return_value = mock_perm

            result = await plugin._run_browser("test task")
            assert "error" in result
            assert "Permission required" in result["error"]
            assert result.get("needs_prompt") is True
            assert result.get("capability") == "browser.run"

    @pytest.mark.asyncio
    async def test_handler_exception_handling(self):
        plugin = BrowserPlugin()

        with patch("zeus.utils.security.get_permission_manager") as mock_pm:
            mock_perm = MagicMock()
            mock_perm.check.return_value = True
            mock_pm.return_value = mock_perm

            # Simulate an exception during agent execution
            with patch("browser_use.Agent", side_effect=Exception("Simulated error")):
                with patch("browser_use.Browser"):
                    result = await plugin._run_browser("test task")
                    assert "error" in result
                    assert "Simulated error" in result["error"]

    @pytest.mark.asyncio
    async def test_handler_success_mocked(self):
        plugin = BrowserPlugin()

        with patch("zeus.utils.security.get_permission_manager") as mock_pm:
            mock_perm = MagicMock()
            mock_perm.check.return_value = True
            mock_pm.return_value = mock_perm

            # Mock the Agent and its context manager
            mock_agent = AsyncMock()
            mock_result = MagicMock()
            mock_result.final_result.return_value = "Task completed successfully"
            mock_result.status = "completed"
            mock_result.cost_usd = 0.001
            mock_result.is_successful.return_value = True
            mock_result.error = None
            mock_result.partial = False

            mock_agent.__aenter__.return_value = mock_agent
            mock_agent.run.return_value = mock_result

            with patch("browser_use.Agent", return_value=mock_agent):
                with patch("browser_use.Browser"):
                    result = await plugin._run_browser("Open https://example.com")

            assert "result" in result
            assert result["result"] == "Task completed successfully"
            assert result["status"] == "completed"
            assert result["cost_usd"] == 0.001
            assert result["is_successful"] is True

    @pytest.mark.asyncio
    async def test_handler_error_from_agent(self):
        plugin = BrowserPlugin()

        with patch("zeus.utils.security.get_permission_manager") as mock_pm:
            mock_perm = MagicMock()
            mock_perm.check.return_value = True
            mock_pm.return_value = mock_perm

            mock_agent = AsyncMock()
            mock_result = MagicMock()
            mock_result.final_result.return_value = ""
            mock_result.status = "failed"
            mock_result.cost_usd = 0.0
            mock_result.is_successful.return_value = False
            mock_result.error = "Navigation timeout"
            mock_result.partial = True

            mock_agent.__aenter__.return_value = mock_agent
            mock_agent.run.return_value = mock_result

            with patch("browser_use.Agent", return_value=mock_agent):
                with patch("browser_use.Browser"):
                    result = await plugin._run_browser("Open https://example.com")

            assert "result" in result
            assert result["status"] == "failed"
            assert result["error"] == "Navigation timeout"
            assert result["is_successful"] is False
            assert result["partial"] is True


class TestBrowserPluginIntegration:
    """Integration-style tests for browser plugin."""

    def test_plugin_can_be_instantiated(self):
        plugin = BrowserPlugin()
        assert plugin.name == "browser"
        assert plugin.version == "0.1.0"
        assert "browser-use" in plugin.description.lower() or "browser" in plugin.description.lower()

    def test_llm_initialization(self):
        plugin = BrowserPlugin()
        # This should not raise if browser-use and ollama are available
        with patch("zeus.config.get_settings") as mock_settings:
            mock_settings.return_value.ollama.model = "qwen2.5-coder:1.5b-instruct"
            mock_settings.return_value.ollama.host = "http://localhost:11434"

            with patch("browser_use.llm.ChatOpenAI") as mock_chat:
                llm = plugin._get_llm()
                mock_chat.assert_called_once_with(
                    model="qwen2.5-coder:1.5b-instruct",
                    base_url="http://localhost:11434/v1",
                    api_key="ollama",
                )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])