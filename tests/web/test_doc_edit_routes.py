"""Dashboard spec edits are queued as runner commands and diffed against the approved doc."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nai.store import Store
from nai.web import create_app


@pytest.fixture
def web(tmp_path: Path):
    db_path = tmp_path / "db.sqlite"
    store = Store(db_path, read_only=False)
    try:
        pid = store.create_project("Doc Edit", "brief", output_root=str(tmp_path / "out"))
        root = store.create_node(pid, "root", "project", spec_text="# Root\n\nOriginal spec.")
    finally:
        store.close()
    client = TestClient(create_app(db_path))
    yield client, db_path, pid, root
    client.close()


def _csrf(client: TestClient) -> str:
    response = client.get("/")
    assert response.status_code == 200
    token = response.cookies.get("nai_csrf")
    assert token
    return token


def test_edit_post_enqueues_command_without_writing_spec(web) -> None:
    client, db_path, pid, root = web
    token = _csrf(client)

    response = client.post(
        f"/projects/{pid}/nodes/{root}/edit",
        data={"csrf_token": token, "spec_text": "# Root\n\nEdited from the dashboard."},
        follow_redirects=False,
    )
    assert response.status_code == 303

    with Store(db_path, read_only=True) as store:
        assert store.get_node(root)["spec_text"] == "# Root\n\nOriginal spec."
        commands = [dict(row) for row in store.conn.execute(
            "SELECT action, node_id, status, payload_json FROM commands WHERE project_id=?", (pid,)
        ).fetchall()]

    assert any(c["action"] == "edit_doc" and c["status"] == "queued" and c["node_id"] == root
               and "Edited from the dashboard." in c["payload_json"] for c in commands)


def test_edit_page_diffs_current_spec_against_approved_doc(web) -> None:
    client, db_path, pid, root = web
    with Store(db_path, read_only=False) as store:
        store.add_approval(root, "component-spec", "approved", note="approved earlier",
                           doc_text="# Root\n\nOriginal spec.", doc_hash="sha256:original")
        store.update_node_spec(root, "# Root\n\nChanged after approval.")

    response = client.get(f"/projects/{pid}/nodes/{root}/edit")

    assert response.status_code == 200
    assert "Diff against last approved" in response.text
    assert "diff-ins" in response.text
    assert "diff-del" in response.text
    assert "Changed after approval." in response.text
