"""The runner and the worker API must agree on where snapshots live.

Regression: build handlers wrote snapshots to ``<workspace>/.nai/snapshots`` while
``nai remote serve`` served ``<db dir>/snapshots``, so a worker's snapshot download
was a 404 for every real project. The other remote tests hand both sides the
same directory explicitly, which hid the mismatch.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from fastapi.testclient import TestClient

from nai.build.jobs import _remote_target
from nai.remote import cli as remote_cli
from nai.remote.server import create_worker_app
from nai.remote.snapshots import default_snapshot_dir, prune_snapshots, snapshot_tree
from nai.store import Store
from tests.remote.conftest import auth
from tests.remote.test_handlers import FakeCtx, _macos_node, _project


def _workspace(root: Path) -> Path:
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "tests" / "a.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
    return root


def test_handler_snapshots_go_next_to_the_store(store, tmp_path) -> None:
    project = _project(store, tmp_path)
    ctx = FakeCtx(store, project, _workspace(tmp_path / "ws"))
    target = _remote_target(ctx, _macos_node(store, project, tmp_path), "verify", "verify",
                            params={"targets": ["tests/a.py"]})
    assert target is not None
    try:
        assert target.snapshot_dir == default_snapshot_dir(store.db_path) == store.db_path.parent / "snapshots"
        assert not target.snapshot_dir.is_relative_to((tmp_path / "ws").resolve())
    finally:
        target.close()


def test_serve_defaults_to_the_same_directory(store, monkeypatch) -> None:
    seen = {}
    monkeypatch.setattr(remote_cli, "serve_worker_api", lambda _store, **kw: seen.update(kw))
    args = argparse.Namespace(db=str(store.db_path), snapshots=None, host="127.0.0.1", port=8765, lease=60.0,
                              certfile=None, keyfile=None, insecure_lan=False)
    assert remote_cli._cmd_serve(args) == 0
    assert seen["snapshot_dir"] == default_snapshot_dir(store.db_path)


def test_worker_downloads_the_snapshot_the_handler_wrote(store, tmp_path, worker, fake_worker) -> None:
    """End to end over the API: handler-built target -> queued task -> worker claims and fetches it."""
    project = _project(store, tmp_path)
    ctx = FakeCtx(store, project, _workspace(tmp_path / "ws"))
    node = _macos_node(store, project, tmp_path)
    ctx.job = {"id": store.create_job(project["id"], "verify", "coder", node_id=node["id"]), "attempt": 1}
    target = _remote_target(ctx, node, "verify", "verify", params={"targets": ["tests/a.py"]})
    assert target is not None
    server_store = Store(store.db_path, allow_thread_sharing=True)
    # Exactly what `nai remote serve --db <store>` would serve, with no --snapshots override.
    api = TestClient(create_worker_app(server_store, snapshot_dir=default_snapshot_dir(store.db_path)))
    downloads: list[int] = []

    def handler(task):
        response = api.get(f"/worker/v1/snapshot/{task['snapshot_sha']}", headers=auth(worker["token"]))
        downloads.append(response.status_code)
        return {"exit_code": 0, "output": "ok\n", "duration": 0.01, "timed_out": False, "toolchains": {}, "error": ""}

    try:
        with fake_worker(store, worker, handler):
            result = target.run(["python", "-m", "pytest", "tests/a.py"], timeout=10)
    finally:
        target.close()
        server_store.close()
    assert downloads == [200]
    assert result.exit_code == 0


def test_pruning_keeps_snapshots_that_pending_tasks_need(tmp_path) -> None:
    out = tmp_path / "snaps"
    out.mkdir()
    names = [f"{c * 64}.tar.gz" for c in "abcd"]
    for i, name in enumerate(names):
        path = out / name
        path.write_bytes(b"x")
        os.utime(path, (1000 + i, 1000 + i))   # a oldest ... d newest
    removed = prune_snapshots(out, keep=1, protect={"a" * 64, "d" * 64})
    assert sorted(p.name for p in removed) == [names[1], names[2]]
    assert sorted(p.name for p in out.iterdir()) == [names[0], names[3]]
    assert prune_snapshots(out, keep=1, protect="a" * 64) == []   # a single sha still works


def test_target_protects_snapshots_of_queued_tasks(store, project, workspace, tmp_path) -> None:
    from nai.remote.target import RemoteTarget

    shared = tmp_path / "shared"
    shared.mkdir()
    queued = "f" * 64
    (shared / f"{queued}.tar.gz").write_bytes(b"other project's pending snapshot")
    other = store.create_project("Other", "brief", workspace_path=tmp_path / "other")
    store.create_remote_task(other, "echo", queued, params={"params": {"message": "x"}}, required_caps=["macos"])
    target = RemoteTarget(workspace, store, project_id=project["id"], recipe="echo", params={"message": "hi"},
                          required_caps=["macos"], snapshot_dir=shared, keep_snapshots=1,
                          worker_wait_seconds=0.01, poll_seconds=0.01)
    assert queued in target._pending_snapshots()
    snapshot_tree(workspace, (".nai",), dest_dir=shared, keep=1, protect=target._pending_snapshots())
    assert (shared / f"{queued}.tar.gz").is_file()


def test_snapshot_never_contains_its_own_output_dir(tmp_path) -> None:
    root = _workspace(tmp_path / "ws")
    inside = root / "archives"
    first = snapshot_tree(root, (), dest_dir=inside)
    second = snapshot_tree(root, (), dest_dir=inside)
    assert first.sha == second.sha            # the first archive was not swept into the second
    assert first.files == 1
