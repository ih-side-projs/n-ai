"""The change-impact page is a read-only dashboard view of ``nai docs impact``."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from nai.store import Store
from nai.web import create_app
from tests.docs.conftest import build_demo


def _client(db_path: Path) -> TestClient:
    return TestClient(create_app(db_path))


def _project_with_docs(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    build_demo(repo)
    db_path = tmp_path / "db.sqlite3"
    with Store(db_path) as store:
        project_id = store.create_project("Impact demo", "A demo project",
                                          workspace_path=tmp_path / "workspace")
        store.update_project(project_id, settings={"import": {"source": str(repo),
                                                              "docs_root": "docs/units"}})
    return db_path, project_id


def test_impact_page_shows_the_unit_report(tmp_path: Path) -> None:
    db_path, project_id = _project_with_docs(tmp_path)
    client = _client(db_path)
    try:
        response = client.get(f"/projects/{project_id}/impact")
    finally:
        client.close()

    assert response.status_code == 200
    assert "Change impact" in response.text
    assert "demo.app.core" in response.text
    assert "demo.app.runner" in response.text
    assert "working tree" in response.text
    assert "Read-only: this page never changes the store or the docs." in response.text


def test_impact_page_without_docs_shows_an_error_not_a_500(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    db_path = tmp_path / "db.sqlite3"
    with Store(db_path) as store:
        project_id = store.create_project("No docs", "A project without unit docs",
                                          workspace_path=workspace)
    client = _client(db_path)
    try:
        response = client.get(f"/projects/{project_id}/impact")
    finally:
        client.close()

    assert response.status_code == 200
    assert "no unit docs" in response.text
    assert "Read-only" not in response.text


def test_impact_page_is_read_only(tmp_path: Path) -> None:
    db_path, project_id = _project_with_docs(tmp_path)
    with Store(db_path, read_only=True) as store:
        before_nodes = [(n["id"], n.get("doc_id")) for n in store.list_all_nodes(project_id)]
        before_project = store.get_project(project_id)

    client = _client(db_path)
    try:
        response = client.get(f"/projects/{project_id}/impact")
    finally:
        client.close()

    assert response.status_code == 200
    assert re.search(r"<form\b[^>]*\bmethod\s*=\s*['\"]?post", response.text, re.I) is None

    with Store(db_path, read_only=True) as store:
        after_nodes = [(n["id"], n.get("doc_id")) for n in store.list_all_nodes(project_id)]
        after_project = store.get_project(project_id)
    assert after_nodes == before_nodes
    assert after_project["settings"] == before_project["settings"]
