"""Tests for full computer access: general fs guard, shell denylist, apps, windows, input, clipboard, docs."""

import asyncio
import inspect
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from zeus.automation.applications import close as apps_close, focus as apps_focus, launch as apps_launch
from zeus.automation.clipboard import history as cb_history, read as cb_read, write as cb_write
from zeus.automation.filesystem import delete as fs_delete, exists as fs_exists, list_dir as fs_list_dir, read_text as fs_read_text, write_text as fs_write_text
from zeus.automation.input import click as input_click, press_key as input_press_key, type_text as input_type_text
from zeus.automation.shell import run as shell_run
from zeus.automation.windows import focus_window as win_focus, get_active_window as win_get_active, list_windows as win_list
from zeus.codebase import get_codebase_root, is_denied_path, resolve_general_path, resolve_in_root
from zeus.config import get_system_prompt
from zeus.plugins.documents import DocumentsPlugin


# --- General path guard ------------------------------------------------------


def test_resolve_general_path_under_home(tmp_path):
    home = Path.home()
    # Relative path -> resolved under $HOME
    resolved = resolve_general_path("Documents/test.txt")
    assert resolved == (home / "Documents/test.txt").resolve()


def test_resolve_general_path_absolute_accepted(tmp_path):
    target = tmp_path / "somefile.txt"
    resolved = resolve_general_path(str(target))
    assert resolved == target.resolve()


def test_resolve_general_path_denylist_env(tmp_path):
    with pytest.raises(PermissionError):
        resolve_general_path("~/.env")


def test_resolve_general_path_denylist_ssh(tmp_path):
    with pytest.raises(PermissionError):
        resolve_general_path("~/.ssh/id_rsa")


def test_resolve_general_path_denylist_pem(tmp_path):
    with pytest.raises(PermissionError):
        resolve_general_path("/tmp/key.pem")


def test_resolve_general_path_denylist_credential(tmp_path):
    with pytest.raises(PermissionError):
        resolve_general_path("~/my_credential_file.txt")


def test_resolve_in_root_unchanged_for_code(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    # code.* tools still use resolve_in_root which is repo-confined
    with pytest.raises(PermissionError):
        resolve_in_root("../outside.txt", root=repo)


# --- fs.* handlers (perm granted, tmp dirs) ----------------------------------


def test_fs_read_write_list_delete_outside_repo(tmp_path, monkeypatch):
    import zeus.automation.plugin as auto

    outside = tmp_path / "outside_dir"
    outside.mkdir()
    (outside / "hello.txt").write_text("world", encoding="utf-8")

    monkeypatch.setattr(auto, "get_codebase_root", lambda: Path("/fake/repo"))

    plugin = auto.AutomationPlugin()
    plugin._perm = auto.PermissionManager()
    plugin.perm.grant("filesystem.read")
    plugin.perm.grant("filesystem.write")
    plugin.perm.grant("filesystem.delete")

    # read
    result = asyncio.run(plugin._fs_read(str(outside / "hello.txt")))
    assert result == {"content": "world"}

    # write
    new_file = outside / "new.txt"
    result = asyncio.run(plugin._fs_write(str(new_file), "new content"))
    assert result["status"] == "ok"
    assert new_file.read_text(encoding="utf-8") == "new content"

    # list
    result = asyncio.run(plugin._fs_list(str(outside)))
    names = [e["name"] for e in result["entries"]]
    assert "hello.txt" in names
    assert "new.txt" in names

    # delete
    result = asyncio.run(plugin._fs_delete(str(new_file)))
    assert result["status"] == "ok"
    assert not new_file.exists()


def test_fs_denylisted_read_returns_error_no_leak(tmp_path, monkeypatch):
    import zeus.automation.plugin as auto

    secret = tmp_path / ".env"
    secret.write_text("SECRET=topsecret", encoding="utf-8")

    monkeypatch.setattr(auto, "get_codebase_root", lambda: Path("/fake/repo"))

    plugin = auto.AutomationPlugin()
    plugin._perm = auto.PermissionManager()
    plugin.perm.grant("filesystem.read")

    result = asyncio.run(plugin._fs_read(str(secret)))
    assert "error" in result
    assert "topsecret" not in str(result)


def test_fs_delete_root_refused(monkeypatch):
    import zeus.automation.plugin as auto

    monkeypatch.setattr(auto, "get_codebase_root", lambda: Path("/fake/repo"))

    plugin = auto.AutomationPlugin()
    plugin._perm = auto.PermissionManager()
    plugin.perm.grant("filesystem.delete")

    result = asyncio.run(plugin._fs_delete("/"))
    assert "error" in result
    assert "Refusing to delete root or home directory" in result["error"]

    result = asyncio.run(plugin._fs_delete(str(Path.home())))
    assert "error" in result
    assert "Refusing to delete root or home directory" in result["error"]


# --- Shell denylist ----------------------------------------------------------


def test_shell_destructive_rm_rf_root_refused():
    result = shell_run("rm -rf /")
    assert result["status"] == "error"
    assert result.get("refused") is True
    assert "guardrail" in result["error"].lower()


def test_shell_destructive_rm_rf_home_refused():
    result = shell_run("rm -rf ~/")
    assert result["status"] == "error"
    assert result.get("refused") is True


def test_shell_destructive_shutdown_refused():
    result = shell_run("shutdown -h now")
    assert result["status"] == "error"
    assert result.get("refused") is True


def test_shell_destructive_mkfs_refused():
    result = shell_run("mkfs.ext4 /dev/sda1")
    assert result["status"] == "error"
    assert result.get("refused") is True


def test_shell_destructive_dd_refused():
    result = shell_run("dd if=/dev/zero of=/dev/sda")
    assert result["status"] == "error"
    assert result.get("refused") is True


def test_shell_normal_command_still_runs(monkeypatch):
    calls = []

    def fake_run(cmd, shell=True, capture_output=True, text=True, timeout=30):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr("zeus.automation.shell.subprocess.run", fake_run)
    result = shell_run("echo hello")
    assert result["status"] == "success"
    assert result["stdout"] == "ok"


def test_shell_output_capped(monkeypatch):
    long_output = "x" * 10000

    def fake_run(cmd, shell=True, capture_output=True, text=True, timeout=30):
        return subprocess.CompletedProcess(cmd, 0, stdout=long_output, stderr="")

    monkeypatch.setattr("zeus.automation.shell.subprocess.run", fake_run)
    result = shell_run("echo long")
    assert result["status"] == "success"
    assert len(result["stdout"]) <= 8000
    assert result["stdout"].startswith("...[truncated]...")


# --- apps.launch with args ---------------------------------------------------


def test_apps_launch_resolves_path_and_args(monkeypatch):
    captured = {}

    def fake_popen(cmd, start_new_session=True):
        captured["cmd"] = cmd
        return MagicMock()

    monkeypatch.setattr("zeus.automation.applications.subprocess.Popen", fake_popen)
    monkeypatch.setattr("shutil.which", lambda x: "/usr/bin/soffice" if x == "soffice" else None)

    result = apps_launch("soffice", ["--writer", "/tmp/test.odt"])
    assert result["status"] == "launched"
    assert captured["cmd"] == ["/usr/bin/soffice", "--writer", "/tmp/test.odt"]


def test_apps_launch_unknown_binary_errors(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda x: None)
    result = apps_launch("nonexistent-app-xyz")
    assert result["status"] == "error"
    assert "not found" in result["error"]


# --- Windows (Hyprland) ------------------------------------------------------


def test_windows_list_parses_hyprctl_json(monkeypatch):
    mock_json = json.dumps([
        {"address": "0x1", "class": "firefox", "title": "Firefox", "pid": 1234, "workspace": {"id": 1}, "mapped": True},
        {"address": "0x2", "class": "code", "title": "VS Code", "pid": 5678, "workspace": {"id": 2}, "mapped": True},
    ])

    def fake_check_output(cmd, text=True, timeout=5):
        if cmd == ["hyprctl", "clients", "-j"]:
            return mock_json
        raise FileNotFoundError()

    monkeypatch.setattr("zeus.automation.windows.subprocess.check_output", fake_check_output)
    monkeypatch.setattr("zeus.automation.windows.shutil.which", lambda x: "hyprctl" if x == "hyprctl" else None)

    result = win_list()
    assert len(result) == 2
    assert result[0]["class"] == "firefox"
    assert result[1]["title"] == "VS Code"


def test_windows_focus_dispatches_address(monkeypatch):
    mock_json = json.dumps([
        {"address": "0x1", "class": "firefox", "title": "Firefox", "pid": 1234},
        {"address": "0x2", "class": "code", "title": "VS Code", "pid": 5678},
    ])

    calls = []

    def fake_check_output(cmd, text=True, timeout=5):
        if cmd == ["hyprctl", "clients", "-j"]:
            return mock_json
        raise FileNotFoundError()

    def fake_run(cmd, check=True, timeout=5):
        calls.append(cmd)
        return MagicMock(returncode=0)

    monkeypatch.setattr("zeus.automation.windows.subprocess.check_output", fake_check_output)
    monkeypatch.setattr("zeus.automation.windows.subprocess.run", fake_run)
    monkeypatch.setattr("zeus.automation.windows.shutil.which", lambda x: "hyprctl" if x == "hyprctl" else None)

    result = win_focus("firefox")
    assert result["status"] == "focused"
    assert result["address"] == "0x1"
    assert calls == [["hyprctl", "dispatch", "focuswindow address:0x1"]]


def test_windows_focus_no_match_returns_error(monkeypatch):
    mock_json = json.dumps([{"address": "0x1", "class": "firefox", "title": "Firefox"}])

    def fake_check_output(cmd, text=True, timeout=5):
        if cmd == ["hyprctl", "clients", "-j"]:
            return mock_json
        raise FileNotFoundError()

    monkeypatch.setattr("zeus.automation.windows.subprocess.check_output", fake_check_output)
    monkeypatch.setattr("zeus.automation.windows.shutil.which", lambda x: "hyprctl" if x == "hyprctl" else None)

    result = win_focus("nonexistent")
    assert result["status"] == "error"
    assert "No matching window found" in result["error"]


def test_windows_active_returns_active(monkeypatch):
    mock_json = json.dumps({"address": "0x2", "class": "code", "title": "VS Code", "pid": 5678, "workspace": {"id": 2}})

    def fake_check_output(cmd, text=True, timeout=5):
        if cmd == ["hyprctl", "activewindow", "-j"]:
            return mock_json
        raise FileNotFoundError()

    monkeypatch.setattr("zeus.automation.windows.subprocess.check_output", fake_check_output)
    monkeypatch.setattr("zeus.automation.windows.shutil.which", lambda x: "hyprctl" if x == "hyprctl" else None)

    result = win_get_active()
    assert result is not None
    assert result["class"] == "code"
    assert result["address"] == "0x2"


# --- Input (wtype) -----------------------------------------------------------


def test_input_type_text_wtype(monkeypatch):
    calls = []

    def fake_run(cmd, check=True, timeout=30):
        calls.append(cmd)
        return MagicMock(returncode=0)

    monkeypatch.setattr("zeus.automation.input.subprocess.run", fake_run)
    monkeypatch.setattr("zeus.automation.input.shutil.which", lambda x: "wtype" if x == "wtype" else None)

    result = input_type_text("hello world")
    assert result["status"] == "ok"
    assert calls == [["wtype", "--", "hello world"]]


def test_input_press_key_single_wtype(monkeypatch):
    calls = []

    def fake_run(cmd, check=True, timeout=10):
        calls.append(cmd)
        return MagicMock(returncode=0)

    monkeypatch.setattr("zeus.automation.input.subprocess.run", fake_run)
    monkeypatch.setattr("zeus.automation.input.shutil.which", lambda x: "wtype" if x == "wtype" else None)

    result = input_press_key("Return")
    assert result["status"] == "ok"
    assert calls == [["wtype", "-k", "Return"]]


def test_input_press_key_combo_ctrl_s_wtype(monkeypatch):
    calls = []

    def fake_run(cmd, check=True, timeout=10):
        calls.append(cmd)
        return MagicMock(returncode=0)

    monkeypatch.setattr("zeus.automation.input.subprocess.run", fake_run)
    monkeypatch.setattr("zeus.automation.input.shutil.which", lambda x: "wtype" if x == "wtype" else None)

    result = input_press_key("ctrl+s")
    assert result["status"] == "ok"
    # wtype -M ctrl -k s -m ctrl
    assert calls[0][:4] == ["wtype", "-M", "ctrl", "-k"]
    assert "s" in calls[0]
    assert "-m" in calls[0]
    assert "ctrl" in calls[0]


def test_input_click_errors_no_xdotool_ydotool(monkeypatch):
    monkeypatch.setattr("zeus.automation.input.shutil.which", lambda x: None)
    result = input_click(100, 200)
    assert result["status"] == "error"
    assert "click unavailable" in result["error"]


# --- Clipboard (wl-copy/wl-paste) --------------------------------------------


def test_clipboard_write_read_wl_copy(monkeypatch):
    captured = {}

    def fake_run(cmd, input=None, text=True, check=True, timeout=5, stdout=None, stderr=None, **kwargs):
        if cmd == ["wl-copy"]:
            captured["stdin"] = input
            return MagicMock(returncode=0)
        if cmd == ["wl-paste", "--no-newline"]:
            return MagicMock(returncode=0, stdout="clipboard content")
        return MagicMock(returncode=1)

    monkeypatch.setattr("zeus.automation.clipboard.subprocess.run", fake_run)
    monkeypatch.setattr("zeus.automation.clipboard.shutil.which", lambda x: "wl-copy" if x in ("wl-copy", "wl-paste") else None)

    cb_write("test content")
    assert captured["stdin"] == "test content"

    content = cb_read()
    assert content == "clipboard content"


def test_clipboard_history_returns_empty():
    assert cb_history() == []


# --- Documents plugin --------------------------------------------------------


def test_documents_plugin_tools_registered():
    plugin = DocumentsPlugin()
    tools = {t.name: t for t in plugin.get_tools()}
    assert "docs.convert" in tools
    assert "docs.create_spreadsheet" in tools
    assert "docs.create_presentation" in tools
    assert tools["docs.convert"].capability == "filesystem.write"
    assert tools["docs.create_spreadsheet"].capability == "filesystem.write"
    assert tools["docs.create_presentation"].capability == "filesystem.write"


def test_create_spreadsheet_writes_xlsx(tmp_path, monkeypatch):
    plugin = DocumentsPlugin()
    out_path = tmp_path / "test.xlsx"

    # Mock openpyxl
    mock_wb = MagicMock()
    mock_ws = MagicMock()
    mock_wb.active = mock_ws
    mock_wb.create_sheet.return_value = mock_ws

    mock_openpyxl = MagicMock()
    mock_openpyxl.Workbook.return_value = mock_wb

    monkeypatch.setitem(sys.modules, "openpyxl", mock_openpyxl)

    result = asyncio.run(plugin._create_spreadsheet(str(out_path), [
        {"name": "Sheet1", "rows": [["A", "B"], ["1", "2"]]},
        {"name": "Sheet2", "rows": [["X", "Y"], ["3", "4"]]},
    ]))

    assert result["status"] == "ok"
    assert result["sheets"] == ["Sheet1", "Sheet2"]
    mock_wb.save.assert_called_once_with(str(out_path))


def test_create_presentation_writes_pptx(tmp_path, monkeypatch):
    plugin = DocumentsPlugin()
    out_path = tmp_path / "test.pptx"

    # Mock python-pptx
    mock_prs = MagicMock()
    mock_slide = MagicMock()
    mock_prs.slides.add_slide.return_value = mock_slide
    mock_prs.slide_layouts = [MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock()]

    mock_pptx = MagicMock()
    mock_pptx.Presentation.return_value = mock_prs
    mock_pptx.util.Inches = lambda x: x
    mock_pptx.util.Pt = lambda x: x

    monkeypatch.setitem(sys.modules, "pptx", mock_pptx)
    monkeypatch.setitem(sys.modules, "pptx.util", mock_pptx.util)

    result = asyncio.run(plugin._create_presentation(str(out_path), [
        {"title": "Title Slide", "bullets": ["Bullet 1", "Bullet 2"]},
        {"title": "Content Slide", "bullets": ["Point A", "Point B"]},
    ]))

    assert result["status"] == "ok"
    assert result["slides"] == 2
    mock_prs.save.assert_called_once_with(str(out_path))


def test_docs_convert_stubbed_subprocess(tmp_path, monkeypatch):
    plugin = DocumentsPlugin()
    src = tmp_path / "source.html"
    src.write_text("<html><body>Hello</body></html>", encoding="utf-8")
    dst = tmp_path / "output.docx"

    def fake_run(cmd, capture_output=True, text=True, timeout=120):
        # Verify the command includes headless, convert-to, and UserInstallation
        assert "--headless" in cmd
        assert "--convert-to" in cmd
        assert "docx" in cmd
        assert any("UserInstallation" in arg for arg in cmd)
        # Create the output file to simulate success
        dst.write_text("fake docx content", encoding="utf-8")
        return MagicMock(returncode=0, stdout="converted", stderr="")

    monkeypatch.setattr("zeus.plugins.documents.subprocess.run", fake_run)
    monkeypatch.setattr("zeus.plugins.documents.shutil.which", lambda x: "soffice" if x == "soffice" else None)

    result = asyncio.run(plugin._convert(str(src), "docx", str(dst)))
    assert result["status"] == "ok"
    assert result["output_path"] == str(dst)


# --- System prompt digest ----------------------------------------------------


def test_system_prompt_mentions_fs_open_and_focus_workflow():
    prompt = get_system_prompt("normal")
    assert "fs.open" in prompt
    assert "windows.active" in prompt or "windows.focus" in prompt
    assert "clipboard.write" in prompt
    assert "input.key" in prompt
    assert "ctrl+v" in prompt.lower() or "ctrl+v" in prompt
    assert "docs.convert" in prompt
    assert "docs.create_spreadsheet" in prompt
    assert "docs.create_presentation" in prompt
    assert "hard stop" in prompt.lower() or "hard stops" in prompt.lower()


def test_system_prompt_mentions_code_edit_repo_confined():
    prompt = get_system_prompt("normal")
    assert "code.edit" in prompt
    assert "confined" in prompt.lower()


# --- Run all tests -----------------------------------------------------------


if __name__ == "__main__":
    pytest.main([__file__, "-v"])