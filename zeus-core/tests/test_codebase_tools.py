"""Tests for codebase confinement, code.edit, prompt digest, and RAG ignoring."""

import asyncio
import inspect
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from zeus.codebase import get_codebase_root, resolve_in_root, run_checks
from zeus.config import CodebaseSettings, get_system_prompt


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    return root


# --- confinement -----------------------------------------------------------


def test_resolve_relative_inside_root_accepted(repo):
    resolved = resolve_in_root("zeus-core/src/zeus/config.py", root=repo)
    assert resolved == (repo / "zeus-core/src/zeus/config.py").resolve()


def test_resolve_dotdot_escape_rejected(repo):
    with pytest.raises(PermissionError):
        resolve_in_root("../outside.txt", root=repo)
    with pytest.raises(PermissionError):
        resolve_in_root("src/../../outside.txt", root=repo)


def test_resolve_absolute_outside_rejected(tmp_path, repo):
    outside = tmp_path / "outside.txt"
    with pytest.raises(PermissionError):
        resolve_in_root(str(outside), root=repo)


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.local",
        "data.db",
        "zeus.sqlite3",
        "key.pem",
        "id.key",
        "my_secret.txt",
        "aws_credential.py",
        ".venv/lib/x.py",
        "node_modules/pkg/index.js",
        "src-tauri/gen/schema.json",
        "dist/bundle.js",
    ],
)
def test_resolve_denylisted_rejected(repo, path):
    with pytest.raises(PermissionError):
        resolve_in_root(path, root=repo)


def test_codebase_settings_default_root_is_repo():
    settings = CodebaseSettings()
    assert settings.index_on_startup is True
    expected = Path(__file__).resolve().parents[2]
    assert Path(settings.root).resolve() == expected
    assert get_codebase_root() == expected


# --- digest ----------------------------------------------------------------


def test_system_prompt_contains_repo_root_and_workflow():
    for mood in (None, "normal", "challenger"):
        prompt = get_system_prompt(mood)
        assert str(get_codebase_root()) in prompt
        assert "rag.search" in prompt
        assert "code.edit" in prompt


# --- code.edit -------------------------------------------------------------


def _code_plugin(monkeypatch, root):
    import zeus.plugins.code_assistant as ca

    monkeypatch.setattr(ca, "get_codebase_root", lambda: root)
    calls = []

    def fake_run_checks(r, rel_path):
        calls.append((r, rel_path))
        return {"command": ["fake-check"], "returncode": 0, "output_tail": "ok"}

    monkeypatch.setattr(ca, "run_checks", fake_run_checks)
    return ca.CodeAssistantPlugin(), calls


def test_code_edit_tools_registered_with_capability():
    from zeus.plugins.code_assistant import CodeAssistantPlugin

    plugin = CodeAssistantPlugin()
    tools = {t.name: t for t in plugin.get_tools()}
    assert tools["code.edit"].capability == "code.edit"
    assert inspect.iscoroutinefunction(tools["code.analyze"].handler)
    assert inspect.iscoroutinefunction(tools["code.edit"].handler)


def test_code_edit_capability_known_and_high_risk():
    from zeus.utils.security import CAPABILITIES, HIGH_RISK, PermissionManager

    assert "code.edit" in CAPABILITIES
    assert "code.edit" in HIGH_RISK
    assert PermissionManager().needs_prompt("code.edit") is True


def test_code_edit_exactly_once_succeeds_with_diff(repo, monkeypatch):
    target = repo / "src" / "sample.py"
    target.parent.mkdir()
    target.write_text("x = 1\nprint(x)\n", encoding="utf-8")
    plugin, calls = _code_plugin(monkeypatch, repo)

    result = asyncio.run(plugin._edit("src/sample.py", "x = 1", "x = 2"))

    assert result["status"] == "ok"
    assert "+x = 2" in result["diff"]
    assert "-x = 1" in result["diff"]
    assert target.read_text(encoding="utf-8") == "x = 2\nprint(x)\n"
    assert len(calls) == 1
    assert result["check"]["returncode"] == 0


def test_code_edit_zero_occurrences_rejected_without_writing(repo, monkeypatch):
    target = repo / "sample.py"
    target.write_text("x = 1\n", encoding="utf-8")
    plugin, calls = _code_plugin(monkeypatch, repo)

    result = asyncio.run(plugin._edit("sample.py", "nope", "y"))

    assert "error" in result
    assert result["occurrences"] == 0
    assert target.read_text(encoding="utf-8") == "x = 1\n"
    assert calls == []


def test_code_edit_multiple_occurrences_rejected_without_writing(repo, monkeypatch):
    target = repo / "sample.py"
    target.write_text("a = 1\na = 1\n", encoding="utf-8")
    plugin, calls = _code_plugin(monkeypatch, repo)

    result = asyncio.run(plugin._edit("sample.py", "a = 1", "a = 2"))

    assert "error" in result
    assert result["occurrences"] == 2
    assert target.read_text(encoding="utf-8") == "a = 1\na = 1\n"
    assert calls == []


def test_code_edit_outside_root_rejected(repo, monkeypatch, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n", encoding="utf-8")
    plugin, _calls = _code_plugin(monkeypatch, repo)

    result = asyncio.run(plugin._edit("../outside.py", "x = 1", "x = 9"))

    assert "error" in result
    assert "Outside ZEUS workspace" in result["error"]
    assert outside.read_text(encoding="utf-8") == "x = 1\n"


# --- run_checks dispatch (subprocess stubbed; no real pytest/tsc) ----------


def _stub_subprocess(monkeypatch):
    calls = []

    def fake_run(cmd, cwd=None, timeout=None, capture_output=None, text=None, **kwargs):
        calls.append({"cmd": cmd, "cwd": cwd, "timeout": timeout})
        return subprocess.CompletedProcess(cmd, 0, stdout="ok out", stderr="")

    monkeypatch.setattr("zeus.codebase.subprocess.run", fake_run)
    return calls


def test_run_checks_python_dispatches_pytest(repo, monkeypatch):
    calls = _stub_subprocess(monkeypatch)
    result = run_checks(repo, repo / "zeus-core/src/x.py")
    assert result["returncode"] == 0
    assert "ok out" in result["output_tail"]
    assert len(calls) == 1
    assert calls[0]["cmd"][0].endswith("python")
    assert "pytest" in calls[0]["cmd"]
    assert calls[0]["cwd"] == str(repo.resolve() / "zeus-core")


def test_run_checks_typescript_dispatches_tsc(repo, monkeypatch):
    calls = _stub_subprocess(monkeypatch)
    result = run_checks(repo, repo / "zeus-ui/src/App.tsx")
    assert result["returncode"] == 0
    assert len(calls) == 1
    assert calls[0]["cmd"][0] == "npm"
    assert "tsc" in calls[0]["cmd"] and "--noEmit" in calls[0]["cmd"]


def test_run_checks_unknown_extension_skipped(repo, monkeypatch):
    calls = _stub_subprocess(monkeypatch)
    result = run_checks(repo, repo / "README.md")
    assert result["skipped"] is True
    assert calls == []


# --- fs.* confinement ------------------------------------------------------


def test_fs_read_general_guard_allows_outside_denies_secrets(repo, monkeypatch, tmp_path):
    import zeus.automation.plugin as auto

    monkeypatch.setattr(auto, "get_codebase_root", lambda: repo)
    inside = repo / "hello.txt"
    inside.write_text("inside", encoding="utf-8")
    (repo / ".env").write_text("SECRET=topsecret", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")

    plugin = auto.AutomationPlugin()
    plugin._perm = auto.PermissionManager()
    plugin.perm.grant("filesystem.read")

    # General fs.read now works anywhere (not repo-confined)
    # But relative paths resolve against $HOME, not repo root
    # So we test with absolute paths
    assert asyncio.run(plugin._fs_read(str(inside))) == {"content": "inside"}
    assert asyncio.run(plugin._fs_read(str(outside))) == {"content": "outside"}
    # Denylisted files still rejected
    denylisted = asyncio.run(plugin._fs_read(str(repo / ".env")))
    assert "error" in denylisted
    assert "topsecret" not in str(denylisted)
    # Relative path resolves to $HOME, not repo
    result = asyncio.run(plugin._fs_read("hello.txt"))
    assert "error" in result  # Not found in $HOME


# --- RAG confinement + ignore dirs -----------------------------------------


def test_rag_index_skips_denylisted_dirs_and_outside(tmp_path, monkeypatch):
    import zeus.plugins.rag as rag_mod
    from zeus.plugins.rag import RAGPlugin

    root = tmp_path / "repo"
    (root / ".venv").mkdir(parents=True)
    (root / "src").mkdir()
    (root / ".venv" / "x.py").write_text("SECRET = 1\n", encoding="utf-8")
    (root / "src" / "main.py").write_text("def hello():\n    return 1\n", encoding="utf-8")

    monkeypatch.setattr(rag_mod, "get_codebase_root", lambda: root.resolve())

    plugin = RAGPlugin.__new__(RAGPlugin)
    plugin.db_path = tmp_path / "rag.db"
    plugin._init_db()
    plugin._embedding_cache = {}
    plugin.settings = SimpleNamespace(
        ollama=SimpleNamespace(host="http://localhost:11434", embed_model="fake"),
        database=SimpleNamespace(path=str(tmp_path / "zeus.db")),
    )

    async def fake_embedding(_text):
        return [1.0, 0.0]

    plugin._get_embedding = fake_embedding  # type: ignore[method-assign]

    result = asyncio.run(plugin._index(str(root), recursive=True))
    assert result["indexed"] == 1

    listed = asyncio.run(plugin._list())
    paths = [d["path"] for d in listed["documents"]]
    assert any(p.endswith("main.py") for p in paths)
    assert not any(".venv" in p for p in paths)

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "evil.py").write_text("x = 1\n", encoding="utf-8")
    rejected = asyncio.run(plugin._index(str(outside), recursive=True))
    assert "error" in rejected
