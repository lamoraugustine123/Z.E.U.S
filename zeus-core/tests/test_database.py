"""Tests for zeus database layer."""

import os
import tempfile

from zeus.database import Database


def test_database_crud(tmp_path):
    db_path = tmp_path / "test.db"
    db = Database(str(db_path))
    assert db_path.exists()

    cid = db.create_conversation(title="Test", model_used="llama3")
    assert cid == 1

    conv = db.get_conversation(cid)
    assert conv is not None
    assert conv["title"] == "Test"

    mid = db.add_message(cid, "user", "hello", metadata={"model": "llama3"})
    assert mid == 1

    msgs = db.get_messages(cid)
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == "hello"

    db.log_automation("shell.execute", "ls", "ok", True)
    logs = db.fetchall("SELECT * FROM automation_logs")
    assert len(logs) == 1

    db.set_setting("theme", "dark")
    assert db.get_setting("theme") == "dark"
