"""Phase 6a: generated projects keep their unit docs canonical (emit + ingest + context pack)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from nai.build.context_pack import _format_ancestor_docs
from nai.docs import emit, frontmatter, ingest, markdown
from nai.store import Store


@pytest.fixture
def store(tmp_path: Path):
    instance = Store(tmp_path / "db.sqlite", read_only=False)
    yield instance
    instance.close()


def _project(store: Store, tmp_path: Path, name: str = "Demo Proj", **kwargs) -> dict:
    pid = store.create_project(name, "brief", output_root=str(tmp_path / "out"), **kwargs)
    return store.get_project(pid)


def _read_doc(workspace: str | Path, node: dict, kind: str) -> tuple[dict, str]:
    path = emit.unit_dir(workspace, node["path"]) / f"{kind}.md"
    return frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc=kind)


def _hierarchy(store: Store, tmp_path: Path) -> tuple[dict, str, str, str, str]:
    """project -> root (system) -> application -> component -> integration."""
    project = _project(store, tmp_path)
    pid = project["id"]
    root = store.create_node(pid, "root", "system", spec_text="# Root\n\nRoot text.")
    app = store.create_node(pid, "app", "application", parent_id=root, spec_text="# App\n\nApp text.")
    comp = store.create_node(pid, "comp", "component", parent_id=app, spec_text="# Comp\n\nComp text.")
    integ = store.create_node(pid, "worker", "integration", parent_id=comp)
    return project, root, app, comp, integ


# --------------------------------------------------------------------------- emit
def test_emit_identity_helpers(tmp_path: Path) -> None:
    project = {"slug": "Demo Project"}
    assert emit.unit_id(project, "App/Core") == "demo-project.app.core"
    assert emit.unit_id(project, "") == "demo-project"
    assert emit.unit_dir(tmp_path, "app/core") == tmp_path / "specs" / "app" / "core"
    assert emit.level_for({"parent_id": None}) == "project"
    assert emit.level_for({"parent_id": "p", "kind": "application"}) == "application"
    assert emit.level_for({"parent_id": "p", "kind": "component"}) == "component"
    assert emit.has_docs({"kind": "integration"}) is False
    assert emit.has_docs({"kind": "component"}) is True


def test_write_node_docs_writes_frontmatter(tmp_path: Path) -> None:
    node = {"name": "core", "path": "app/core", "kind": "component", "parent_id": "p",
            "spec_text": "# Core\n\nCore work.", "contract": {"api": "v1"}}
    hashes = emit.write_node_docs(tmp_path, {"slug": "demo"}, node, parent_unit="demo.app",
                                  uses=["demo.app.z", "demo.app.a"])
    directory = tmp_path / "specs" / "app" / "core"
    assert sorted(p.name for p in directory.iterdir()) == ["design.md", "functional.md", "interface.md"]
    assert set(hashes) == {"functional", "design", "interface"}

    meta = {}
    for kind in ("functional", "design", "interface"):
        meta[kind], _body = _read_doc(tmp_path, node, kind)
        assert meta[kind]["id"] == "demo.app.core"
        assert meta[kind]["parent"] == "demo.app"
        assert meta[kind]["level"] == "component"
        assert meta[kind]["doc"] == kind
    assert meta["functional"]["title"] == "Core"
    assert meta["functional"]["code_paths"] == []
    assert meta["interface"]["uses"] == ["demo.app.a", "demo.app.z"]
    assert meta["interface"]["interface_source"] == "contract"


def test_write_node_docs_contract_round_trips(tmp_path: Path) -> None:
    node = {"name": "core", "path": "core", "kind": "component", "parent_id": "p",
            "spec_text": "# Core", "contract": {"api": "v1", "entities": ["a"]}}
    emit.write_node_docs(tmp_path, {"slug": "demo"}, node, parent_unit="demo", uses=[])
    _meta, body = _read_doc(tmp_path, node, "interface")
    assert emit.contract_from_body(body) == {"api": "v1", "entities": ["a"]}


def test_write_node_docs_is_idempotent(tmp_path: Path) -> None:
    node = {"name": "core", "path": "core", "kind": "component", "parent_id": "p",
            "spec_text": "# Core\n\nBody.", "contract": {"api": "v1"}}
    emit.write_node_docs(tmp_path, {"slug": "demo"}, node, parent_unit="demo", uses=[])
    paths = sorted((tmp_path / "specs").rglob("*.md"))
    contents = {p: p.read_text(encoding="utf-8") for p in paths}
    for path in paths:
        os.utime(path, (1_000_000_000, 1_000_000_000))
    before = {p: p.stat().st_mtime_ns for p in paths}

    emit.write_node_docs(tmp_path, {"slug": "demo"}, node, parent_unit="demo", uses=[])

    assert {p: p.stat().st_mtime_ns for p in paths} == before
    assert {p: p.read_text(encoding="utf-8") for p in paths} == contents


def test_write_node_docs_preserves_status(tmp_path: Path) -> None:
    node = {"name": "core", "path": "core", "kind": "component", "parent_id": "p",
            "spec_text": "# Core\n\nBody.", "contract": {"api": "v1"}}
    emit.write_node_docs(tmp_path, {"slug": "demo"}, node, parent_unit="demo", uses=[])
    path = tmp_path / "specs" / "core" / "functional.md"
    meta, body = frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc="functional")
    meta = dict(meta, status="reviewed")
    path.write_text(frontmatter.render(meta) + body, encoding="utf-8")

    emit.write_node_docs(tmp_path, {"slug": "demo"}, node, parent_unit="demo", uses=[])

    after, _ = frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc="functional")
    assert after["status"] == "reviewed"


# --------------------------------------------------------------------------- store writes
def test_create_node_writes_unit_docs_not_legacy_spec(tmp_path: Path, store: Store) -> None:
    project = _project(store, tmp_path)
    root = store.create_node(project["id"], "root", "system", spec_text="# Root\n\nRoot purpose.")
    workspace = Path(project["workspace_path"])
    node = store.get_node(root)

    assert node["doc_id"] == emit.unit_id(project, "")
    assert set(node["doc_hashes"]) == {"functional", "design", "interface"}
    for kind in ("functional", "design", "interface"):
        assert (emit.unit_dir(workspace, "") / f"{kind}.md").is_file()
    assert not (workspace / "SPEC.md").exists()
    assert not list(workspace.rglob("SPEC.md"))


def test_update_node_spec_rewrites_functional_doc(tmp_path: Path, store: Store) -> None:
    project = _project(store, tmp_path)
    root = store.create_node(project["id"], "root", "system", spec_text="# Root\n\nOriginal.")
    store.update_node_spec(root, "# Root\n\nUpdated purpose.")

    _meta, body = _read_doc(project["workspace_path"], store.get_node(root), "functional")
    assert body.strip() == "# Root\n\nUpdated purpose."
    assert store.get_node(root)["spec_text"] == "# Root\n\nUpdated purpose."


def test_set_node_dependencies_updates_interface_uses(tmp_path: Path, store: Store) -> None:
    project = _project(store, tmp_path)
    root = store.create_node(project["id"], "root", "system", spec_text="# Root")
    app = store.create_node(project["id"], "app", "application", parent_id=root, spec_text="# App")
    first = store.create_node(project["id"], "first", "component", parent_id=app, spec_text="# First")
    second = store.create_node(project["id"], "second", "component", parent_id=app, spec_text="# Second")

    store.set_node_dependencies(second, [first])

    meta, _body = _read_doc(project["workspace_path"], store.get_node(second), "interface")
    assert meta["uses"] == [emit.unit_id(project, store.get_node(first)["path"])]


def test_integration_and_imported_projects_get_no_docs(tmp_path: Path, store: Store) -> None:
    project = _project(store, tmp_path)
    integ = store.create_node(project["id"], "worker", "integration")
    assert store.get_node(integ)["doc_hashes"] == {}
    assert not store.get_node(integ)["doc_id"]
    assert not emit.unit_dir(project["workspace_path"], store.get_node(integ)["path"]).exists()

    imported = _project(store, tmp_path, name="Imported Proj", settings={"import": {"source": "/src"}})
    store.create_node(imported["id"], "root", "system", spec_text="# Imported")
    assert not (Path(imported["workspace_path"]) / "specs").exists()


# --------------------------------------------------------------------------- sync_project
def test_sync_project_ingests_hand_edited_functional_doc(tmp_path: Path, store: Store) -> None:
    project, root, *_ = _hierarchy(store, tmp_path)
    path = emit.unit_dir(project["workspace_path"], "") / "functional.md"
    meta, _body = frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc="functional")
    path.write_text(frontmatter.render(meta) + "\n# Root\n\nHand edited outside the runner.\n",
                    encoding="utf-8")

    changed = ingest.sync_project(store, store.get_project(project["id"]))

    assert changed == [emit.unit_id(project, "")]
    assert store.get_node(root)["spec_text"].strip() == "# Root\n\nHand edited outside the runner."
    events = [e for e in store.list_events(project["id"]) if e["type"] == "docs.ingested"]
    assert events and events[-1]["node_id"] == root
    assert ingest.sync_project(store, store.get_project(project["id"])) == []


def test_sync_project_ingests_interface_contract_edit(tmp_path: Path, store: Store) -> None:
    project = _project(store, tmp_path)
    root = store.create_node(project["id"], "root", "system", spec_text="# Root")
    app = store.create_node(project["id"], "app", "application", parent_id=root,
                            spec_text="# App", contract={"api": "v1"})
    path = emit.unit_dir(project["workspace_path"], store.get_node(app)["path"]) / "interface.md"
    meta, body = frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc="interface")
    block = markdown.machine_blocks(body)[0]
    new_body = markdown.replace_block_body(body, block, json.dumps({"api": "v2"}))
    path.write_text(frontmatter.render(meta) + new_body, encoding="utf-8")

    changed = ingest.sync_project(store, store.get_project(project["id"]))

    assert emit.unit_id(project, "app") in changed
    assert store.get_node(app)["contract"] == {"api": "v2"}


def test_sync_project_writes_index_md(tmp_path: Path, store: Store) -> None:
    project, root, *_ = _hierarchy(store, tmp_path)
    index = Path(project["workspace_path"]) / "specs" / "INDEX.md"
    assert not index.exists()

    assert ingest.sync_project(store, store.get_project(project["id"])) == []

    assert index.is_file()
    text = index.read_text(encoding="utf-8")
    assert "# Unit index" in text
    assert emit.unit_id(project, "") in text


# --------------------------------------------------------------------------- context pack
def test_ancestor_docs_include_enclosing_functional_docs(tmp_path: Path, store: Store) -> None:
    project, _root, _app, comp, _integ = _hierarchy(store, tmp_path)
    section = _format_ancestor_docs(store, store.get_project(project["id"]), store.get_node(comp))

    assert "Root text." in section
    assert "App text." in section
    assert "Comp text." not in section       # the unit's own spec is not repeated
    assert section.startswith("## Enclosing Units")


def test_ancestor_docs_empty_without_unit_docs(tmp_path: Path, store: Store) -> None:
    project = _project(store, tmp_path, name="No Docs")
    root = store.create_node(project["id"], "introot", "integration")

    assert _format_ancestor_docs(store, store.get_project(project["id"]), store.get_node(root)) == ""


def test_ancestor_docs_include_parent_for_integration_node(tmp_path: Path, store: Store) -> None:
    project, _root, _app, _comp, integ = _hierarchy(store, tmp_path)
    section = _format_ancestor_docs(store, store.get_project(project["id"]), store.get_node(integ))

    assert "Comp text." in section           # the integration node uses its parent unit's docs
    assert "Root text." in section
