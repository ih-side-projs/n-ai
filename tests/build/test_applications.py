"""Build-side per-application adapter and workspace selection."""

from __future__ import annotations

from types import SimpleNamespace

from nai.build import jobs as build_jobs
from nai.langs import registry
from nai.store import Store


def _multi_app_project(tmp_path):
    store = Store(tmp_path / "build.sqlite3", read_only=False)
    ws = tmp_path / "ws"
    ws.mkdir()
    pid = store.create_project("Multi", "brief", workspace_path=ws, settings={"language": ""})
    root = store.create_node(pid, "root", "project")
    server = store.create_node(pid, "server-daemon", "application", parent_id=root,
                               settings={"language": "go", "package_name": "server-daemon"})
    router = store.create_node(pid, "router", "component", parent_id=server)
    phone = store.create_node(pid, "phone-ui", "application", parent_id=root,
                              settings={"language": "typescript", "package_name": "phone-ui"})
    job_list = store.create_node(pid, "job-list", "component", parent_id=phone)
    return store, pid, ws, root, server, router, phone, job_list


def _ctx(project, node, store):
    return SimpleNamespace(project=project, node=node, store=store,
                           ws=SimpleNamespace(root=project["workspace_path"]))


def test_each_application_builds_with_its_own_adapter(tmp_path):
    store, pid, _ws, _root, _server, router, _phone, job_list = _multi_app_project(tmp_path)
    try:
        project = store.get_project(pid)
        assert build_jobs._adapter_for(project, store.get_node(router), store).id == "go"
        assert build_jobs._adapter_for(project, store.get_node(job_list), store).id == "typescript"
    finally:
        store.close()


def test_each_application_gets_its_own_workspace(tmp_path):
    store, pid, ws, _root, _server, router, _phone, job_list = _multi_app_project(tmp_path)
    try:
        project = store.get_project(pid)
        router_ctx = _ctx(project, store.get_node(router), store)
        job_list_ctx = _ctx(project, store.get_node(job_list), store)
        assert build_jobs._node_workspace(router_ctx) == ws / "apps" / "server-daemon"
        assert build_jobs._node_workspace(job_list_ctx) == ws / "apps" / "phone-ui"
        # The project view carries the application's package name and language.
        view = build_jobs._node_project(job_list_ctx)
        assert view["settings"]["package_name"] == "phone-ui"
        assert view["settings"]["language"] == "typescript"
        assert view["name"] == "phone-ui"
    finally:
        store.close()


def test_single_application_projects_keep_the_flat_workspace(tmp_path):
    store = Store(tmp_path / "flat.sqlite3", read_only=False)
    ws = tmp_path / "flat"
    ws.mkdir()
    try:
        pid = store.create_project("Flat", "brief", workspace_path=ws, settings={"language": "python"})
        root = store.create_node(pid, "root", "project")
        comp = store.create_node(pid, "core", "component", parent_id=root)
        project = store.get_project(pid)
        ctx = _ctx(project, store.get_node(comp), store)
        assert build_jobs._node_workspace(ctx) == ws
        assert build_jobs._node_project(ctx) is project
        assert build_jobs._adapter_for(project, store.get_node(comp), store).id == "python"
    finally:
        store.close()


def test_an_undecided_application_blocks_the_build_with_a_clear_message(tmp_path):
    store = Store(tmp_path / "undecided.sqlite3", read_only=False)
    try:
        pid = store.create_project("Undecided", "brief", settings={"language": ""})
        root = store.create_node(pid, "root", "project")
        app = store.create_node(pid, "phone-ui", "application", parent_id=root)
        comp = store.create_node(pid, "job-list", "component", parent_id=app)
        project = store.get_project(pid)
        try:
            build_jobs._adapter_for(project, store.get_node(comp), store)
        except registry.UnknownLanguageError as exc:
            assert "choose one in the dashboard" in str(exc)
        else:  # pragma: no cover - must raise
            raise AssertionError("expected UnknownLanguageError")
    finally:
        store.close()
