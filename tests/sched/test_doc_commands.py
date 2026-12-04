"""Phase 6a runner commands: edit_doc, mark_stale, set_language and doc-aware approvals."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from nai.docs import emit
from nai.sched import Runner, SchedConfig
from nai.store import Store


def _latest_command(store: Store, action: str) -> dict:
    row = store.conn.execute(
        "SELECT * FROM commands WHERE action=? ORDER BY rowid DESC LIMIT 1", (action,)
    ).fetchone()
    assert row is not None, f"no {action} command recorded"
    return dict(row)


@pytest.fixture
def env(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite", read_only=False)
    pid = store.create_project("Commands", "brief", output_root=str(tmp_path / "out"))
    project = store.get_project(pid)
    root = store.create_node(pid, "root", "project", spec_text="# Root\n\nRoot purpose.")
    app = store.create_node(pid, "web", "application", parent_id=root, spec_text="# App\n\nApp purpose.")
    comp = store.create_node(pid, "comp", "component", parent_id=app, spec_text="# Comp\n\nComp purpose.")
    runner = Runner(store, None, sched=SchedConfig(poll_seconds=0.01), state_dir=tmp_path / "state")

    def process() -> None:
        runner._process_commands()

    yield SimpleNamespace(store=store, pid=pid, project=project, root=root, app=app, comp=comp,
                          runner=runner, process=process, tmp_path=tmp_path)
    runner.close()
    store.close()


def test_edit_doc_applies_body_and_rejects_bad_payloads(env) -> None:
    env.store.enqueue_command(env.pid, "edit_doc", node_id=env.root,
                              payload={"doc": "functional", "body": "# Root\n\nEdited body."})
    env.process()
    command = _latest_command(env.store, "edit_doc")
    assert command["status"] == "succeeded", command["error"]
    assert env.store.get_node(env.root)["spec_text"] == "# Root\n\nEdited body."
    path = emit.unit_dir(env.project["workspace_path"], "") / "functional.md"
    assert "Edited body." in path.read_text(encoding="utf-8")

    env.store.enqueue_command(env.pid, "edit_doc", node_id=env.root,
                              payload={"doc": "design", "body": "not editable"})
    env.process()
    command = _latest_command(env.store, "edit_doc")
    assert command["status"] == "failed"
    assert "only the functional doc" in command["error"]

    env.store.enqueue_command(env.pid, "edit_doc", node_id=env.root, payload={"doc": "functional"})
    env.process()
    command = _latest_command(env.store, "edit_doc")
    assert command["status"] == "failed"
    assert "payload.body" in command["error"]


def test_edit_doc_rejects_node_from_another_project(env) -> None:
    other_pid = env.store.create_project("Other", "brief", output_root=str(env.tmp_path / "out"))
    other_root = env.store.create_node(other_pid, "root", "project", spec_text="# Other")

    error = env.runner.commands.process({
        "project_id": env.pid, "node_id": other_root, "action": "edit_doc",
        "payload": {"doc": "functional", "body": "# Hijacked"},
    })

    assert error and "not found in project" in error
    assert env.store.get_node(other_root)["spec_text"] == "# Other"


def test_mark_stale_transitions_and_records_event(env) -> None:
    env.store.enqueue_command(env.pid, "mark_stale", node_id=env.root, payload={"note": "out of date"})
    env.process()

    command = _latest_command(env.store, "mark_stale")
    assert command["status"] == "succeeded", command["error"]
    assert env.store.get_node(env.root)["status"] == "stale"
    events = [e for e in env.store.list_events(env.pid) if e["type"] == "node.stale"]
    assert events and events[-1]["node_id"] == env.root


def test_set_language_sets_and_clears_application_language(env) -> None:
    env.store.enqueue_command(env.pid, "set_language", node_id=env.app,
                              payload={"language": "typescript"})
    env.process()
    command = _latest_command(env.store, "set_language")
    assert command["status"] == "succeeded", command["error"]
    assert env.store.get_node(env.app)["settings"]["language"] == "typescript"

    env.store.enqueue_command(env.pid, "set_language", node_id=env.app, payload={"language": ""})
    env.process()
    command = _latest_command(env.store, "set_language")
    assert command["status"] == "succeeded", command["error"]
    assert "language" not in env.store.get_node(env.app)["settings"]


def test_set_language_rejects_non_application_node(env) -> None:
    env.store.enqueue_command(env.pid, "set_language", node_id=env.comp,
                              payload={"language": "typescript"})
    env.process()

    command = _latest_command(env.store, "set_language")
    assert command["status"] == "failed"
    assert "only application specs" in command["error"]


def test_set_language_rejects_unsupported_language(env) -> None:
    env.store.enqueue_command(env.pid, "set_language", node_id=env.app, payload={"language": "cobol"})
    env.process()

    command = _latest_command(env.store, "set_language")
    assert command["status"] == "failed"
    assert "unsupported language" in command["error"]
    assert "language" not in env.store.get_node(env.app)["settings"]


def test_approve_records_reviewed_doc_hash_and_text(env) -> None:
    expected_body, expected_hash = emit.read_doc(env.project["workspace_path"], env.project,
                                                 env.store.get_node(env.root), "functional")

    env.store.enqueue_command(env.pid, "approve", node_id=env.root,
                              payload={"stage": "component-spec", "note": "looks right"})
    env.process()

    command = _latest_command(env.store, "approve")
    assert command["status"] == "succeeded", command["error"]
    approval = env.store.list_approvals(env.root)[-1]
    assert approval["stage"] == "component-spec"
    assert approval["decision"] == "approved"
    assert approval["doc_hash"] == expected_hash
    assert approval["doc_text"] == expected_body.strip()
