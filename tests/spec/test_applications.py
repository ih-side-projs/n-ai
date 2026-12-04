"""Multi-application projects: decompose, planner and per-application language."""

from __future__ import annotations

from types import SimpleNamespace

from nai.spec import jobs as spec_jobs
from nai.spec import plugin as spec_plugin


class _Store:
    """In-memory store covering what the spec handlers/planner touch."""

    def __init__(self) -> None:
        self.settings: dict = {}
        self.nodes: list[dict] = [
            {"id": "root", "name": "root", "kind": "project", "status": "draft",
             "parent_id": None, "contract": {}, "spec_text": "", "settings": {}}
        ]
        self.created_jobs: list[tuple[str, str | None]] = []
        self.contracts: dict[str, dict] = {}
        self._seq = 0

    def update_project(self, project_id: str, *, settings: dict) -> None:
        self.settings = settings

    def list_nodes(self, project_id: str, parent_id: str | None = None) -> list[dict]:
        return [n for n in self.nodes if n.get("parent_id") == parent_id]

    def get_node(self, node_id: str) -> dict | None:
        return next((n for n in self.nodes if n["id"] == node_id), None)

    def create_node(self, project_id, name, kind, *, parent_id=None, objective="", depends_on=(),
                    settings=None, contract=None):
        self._seq += 1
        node = {"id": f"n{self._seq}", "name": name, "kind": kind, "parent_id": parent_id,
                "status": "draft", "objective": objective, "depends_on": list(depends_on),
                "settings": dict(settings or {}), "contract": dict(contract or {}), "spec_text": ""}
        self.nodes.append(node)
        return node["id"]

    def update_node_contract(self, node_id: str, contract: dict) -> None:
        self.contracts[node_id] = contract
        self.get_node(node_id)["contract"] = contract

    def update_node_settings(self, node_id: str, settings: dict) -> None:
        self.get_node(node_id)["settings"] = dict(settings)

    def update_node_spec(self, node_id: str, text: str) -> None:
        self.get_node(node_id)["spec_text"] = text

    def transition_node_status(self, node_id: str, status: str, note: str = "") -> None:
        self.get_node(node_id)["status"] = status

    def create_job(self, project_id, kind, role, *, node_id=None, attempt=1, input_ref=None):
        self.created_jobs.append((kind, node_id))
        return f"j-{kind}"


def _ctx(store: _Store, *, node: dict | None = None, settings: dict | None = None):
    events: list[tuple] = []
    project = {"id": "p", "brief": "Build two programs", "settings": settings or {},
               "workspace_path": "/tmp/does-not-matter"}
    return SimpleNamespace(
        check=lambda: None,
        project=project,
        node=node or store.nodes[0],
        store=store,
        job={"id": "j", "input_ref": {}},
        event=lambda *a, **kw: events.append((a, kw)),
        artifact=lambda *a, **kw: None,
    ), events


def _decompose_payload(**overrides):
    base = {
        "components": [],
        "shared_entities": [{"name": "Job", "description": "A unit of work", "fields": []}],
        "external_inputs": [{"name": "request", "description": "incoming", "source": "user"}],
        "external_outputs": [{"name": "report", "description": "outgoing", "destination": "file"}],
    }
    base.update(overrides)
    return base



def test_decompose_creates_one_application_per_program(monkeypatch):
    from pathlib import Path

    store = _Store()
    ctx, events = _ctx(store, settings={"language": ""})
    monkeypatch.setattr(spec_jobs, "_workspace_root", lambda _ctx: Path("/tmp/ws"))
    monkeypatch.setattr(spec_jobs, "_call_structured", lambda *a, **kw: _decompose_payload(
        applications=[
            {"name": "server-daemon", "objective": "Serve the API over the network",
             "language": "go", "platform": "linux",
             "components": [{"name": "router", "objective": "Route API requests", "depends_on": []}]},
            {"name": "phone-ui", "objective": "Show the jobs on a phone",
             "language": "typescript",
             "components": [{"name": "job-list", "objective": "List jobs for the user", "depends_on": []}]},
        ],
    ))

    result = spec_jobs.handle_decompose(ctx)

    assert result.get("ok") is not False
    apps = [n for n in store.nodes if n["kind"] == "application"]
    assert {a["name"] for a in apps} == {"server-daemon", "phone-ui"}
    assert {a["settings"]["language"] for a in apps} == {"go", "typescript"}
    for app in apps:
        children = store.list_nodes("p", parent_id=app["id"])
        assert [c["kind"] for c in children] == ["component"]
        assert store.get_node(children[0]["id"])["parent_id"] == app["id"]
    # The root's only children are the application specs, never components.
    assert {c["kind"] for c in store.list_nodes("p", parent_id="root")} == {"application"}
    assert any(args[0] == "spec.decompose_applications" for args, _ in events)
    assert store.settings["component_map"]["applications"][0]["name"] == "server-daemon"


def test_single_application_keeps_components_under_the_root_and_adopts_its_language(monkeypatch):
    from pathlib import Path

    store = _Store()
    ctx, _events = _ctx(store, settings={"language": ""})
    monkeypatch.setattr(spec_jobs, "_workspace_root", lambda _ctx: Path("/tmp/ws"))
    monkeypatch.setattr(spec_jobs, "_call_structured", lambda *a, **kw: _decompose_payload(
        applications=[{
            "name": "only-app", "objective": "The whole program", "language": "rust",
            "components": [{"name": "core", "objective": "Do the work", "depends_on": []}],
        }],
    ))

    spec_jobs.handle_decompose(ctx)

    assert not [n for n in store.nodes if n["kind"] == "application"]
    children = store.list_nodes("p", parent_id="root")
    assert [c["name"] for c in children] == ["core"]
    assert store.settings["language"] == "rust"
    assert store.settings["target_env"]["language"] == "Rust 1.75 (edition 2021)"


def test_application_nodes_get_their_spec_then_their_contract():
    store = _Store()
    app_id = store.create_node("p", "phone-ui", "application", parent_id="root",
                               settings={"language": "typescript"})
    store.create_node("p", "job-list", "component", parent_id=app_id)
    store.update_node_contract(app_id, {"components": [], "shared_entities": [], "external_inputs": []})
    store.get_node(app_id)["status"] = "approved"
    pc = SimpleNamespace(store=store, project={"id": "p", "settings": {}},
                         nodes=store.nodes, jobs=[],
                         active_jobs=lambda nid: [])

    spec_plugin.plan(pc)

    assert ("component_spec", app_id) in store.created_jobs

    store.created_jobs.clear()
    store.update_node_spec(app_id, "# Component: phone-ui\n")
    spec_plugin.plan(pc)
    assert ("interfaces", app_id) in store.created_jobs


def test_components_wait_for_their_application_contract():
    store = _Store()
    app_id = store.create_node("p", "phone-ui", "application", parent_id="root",
                               settings={"language": "typescript"})
    comp_id = store.create_node("p", "job-list", "component", parent_id=app_id)
    store.update_node_contract(app_id, {"components": [], "shared_entities": [], "external_inputs": []})
    store.get_node(comp_id)["status"] = "approved"
    pc = SimpleNamespace(store=store, project={"id": "p", "settings": {}},
                         nodes=store.nodes, jobs=[],
                         active_jobs=lambda nid: [])

    spec_plugin.plan(pc)

    assert ("interfaces", app_id) in store.created_jobs
    assert ("component_spec", comp_id) not in store.created_jobs

    store.created_jobs.clear()
    store.update_node_contract(app_id, {"components": [{"name": "job-list"}], "scenarios": []})
    spec_plugin.plan(pc)
    assert ("component_spec", comp_id) in store.created_jobs


def test_multi_application_root_is_not_sent_to_interfaces():
    store = _Store()
    store.update_node_contract("root", {"components": [], "applications": [{"name": "a"}, {"name": "b"}]})
    store.create_node("p", "a", "application", parent_id="root")
    pc = SimpleNamespace(store=store, project={"id": "p", "settings": {}},
                         nodes=store.nodes, jobs=[],
                         active_jobs=lambda nid: [])

    spec_plugin.plan(pc)

    assert ("interfaces", "root") not in store.created_jobs
    assert store.get_node("root")["status"] == "awaiting_approval"


def test_intake_failure_puts_the_questions_back(monkeypatch):
    store = _Store()
    settings = {
        "intake": {"description": "x", "answers": {"Q1": "developers"}},
        "intake_complete": False,
        "intake_waiting": False,
        "intake_questions": [{"id": "Q1", "question": "Who will use it?", "why": "scope"}],
    }
    ctx, events = _ctx(store, settings=settings)

    def _boom(*args, **kwargs):
        raise RuntimeError("Structured output failed after 3 repairs")

    monkeypatch.setattr(spec_jobs, "_call_structured", _boom)

    result = spec_jobs.handle_intake(ctx)

    assert result.get("ok") is False
    assert store.settings["intake_waiting"] is True
    assert store.settings["intake_questions"][0]["id"] == "Q1"
    assert any(args[0] == "spec.intake_failed" for args, _ in events)
