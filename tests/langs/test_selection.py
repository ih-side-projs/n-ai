"""Per-application language selection (project spec -> application -> component)."""

from __future__ import annotations

from nai.langs import registry, selection
from nai.store import Store


def _tree(tmp_path):
    store = Store(tmp_path / "selection.sqlite3", read_only=False)
    pid = store.create_project("Multi", "brief", settings={"language": ""})
    root = store.create_node(pid, "root", "project")
    app = store.create_node(pid, "phone-ui", "application", parent_id=root,
                            settings={"language": "typescript", "package_name": "phone-ui"})
    comp = store.create_node(pid, "button", "component", parent_id=app)
    return store, pid, root, app, comp


def test_application_language_applies_to_its_components(tmp_path):
    store, pid, root, app, comp = _tree(tmp_path)
    try:
        project = store.get_project(pid)
        assert selection.language_id_for_node(project, store.get_node(app), store) == "typescript"
        assert selection.language_id_for_node(project, store.get_node(comp), store) == "typescript"
        # The root (project spec) has no language of its own.
        assert selection.language_id_for_node(project, store.get_node(root), store) is None
        assert selection.adapter_for_node(project, store.get_node(comp), store).id == "typescript"
    finally:
        store.close()


def test_project_language_is_the_fallback_for_single_application_projects(tmp_path):
    store = Store(tmp_path / "single.sqlite3", read_only=False)
    try:
        pid = store.create_project("Single", "brief", settings={"language": "go"})
        root = store.create_node(pid, "root", "project")
        comp = store.create_node(pid, "api", "component", parent_id=root)
        project = store.get_project(pid)
        assert selection.language_id_for_node(project, store.get_node(comp), store) == "go"
    finally:
        store.close()


def test_undecided_language_raises_an_actionable_error(tmp_path):
    store = Store(tmp_path / "undecided.sqlite3", read_only=False)
    try:
        pid = store.create_project("Undecided", "brief", settings={"language": ""})
        root = store.create_node(pid, "root", "project")
        project = store.get_project(pid)
        assert selection.language_id_for_node(project, store.get_node(root), store) is None
        try:
            selection.adapter_for_node(project, store.get_node(root), store)
        except registry.UnknownLanguageError as exc:
            assert "choose one in the dashboard" in str(exc)
        else:  # pragma: no cover - the call must raise
            raise AssertionError("expected UnknownLanguageError")
    finally:
        store.close()


def test_contract_language_is_used_when_nothing_is_configured(tmp_path):
    store = Store(tmp_path / "contract.sqlite3", read_only=False)
    try:
        pid = store.create_project("Contract", "brief", settings={"language": ""})
        root = store.create_node(pid, "root", "project", contract={"language": "rust", "components": []})
        project = store.get_project(pid)
        assert selection.language_id_for_node(project, store.get_node(root), store) == "rust"
    finally:
        store.close()


def test_application_nodes_store_settings(tmp_path):
    store, pid, _root, app, _comp = _tree(tmp_path)
    try:
        node = store.get_node(app)
        assert node["kind"] == "application"
        assert node["settings"]["language"] == "typescript"
        store.update_node_settings(app, {"language": "go", "platform": "linux"})
        assert store.get_node(app)["settings"] == {"language": "go", "platform": "linux"}
        # A component with no settings decodes to an empty dict, never None.
        assert store.get_node(_comp)["settings"] == {}
    finally:
        store.close()


def test_application_settings_helper_normalises_values():
    assert selection.application_settings("Go") == {"language": "go"}
    assert selection.application_settings("rust", platform="macos", package_name="daemon") == {
        "language": "rust",
        "platform": "macos",
        "package_name": "daemon",
    }
    assert selection.application_settings("", platform="any") == {"language": ""}
