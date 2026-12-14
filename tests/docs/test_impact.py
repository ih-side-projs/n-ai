"""Tests for ``nai docs impact``: changed units, the STO-5 impact set, tasks and the request proposal.

Everything runs against a temporary repository and a temporary store; nothing under ``.nai/`` or
``outputs/`` is touched. The deterministic steps are checked without a model, and the one model answer
(``--request``) is checked through the same structured-output seam with a recording stub client.
"""
from __future__ import annotations

import json
import shutil

import pytest

from nai import promptstore
from nai.docs import cli, impact, index, ingest, tree
from nai.store import Store

from .conftest import append_body, build_demo, edit_frontmatter, replace_todos

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is required for these tests")


def git(repo, *args: str) -> str:
    import subprocess

    result = subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=t@example.com",
                             *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def commit(repo, message: str = "change") -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def project(tmp_path):
    """A demo repository committed, imported and returned with its docs root and store."""
    repo = tmp_path / "repo"
    repo.mkdir()
    docs = build_demo(repo)
    git(repo, "init", "-q")
    commit(repo, "init")
    with Store(tmp_path / "state" / "nai.sqlite3") as store:
        report = ingest.import_repo(store, repo, output_root=tmp_path / "out")
        assert report.ok and not report.refused
        yield {"repo": repo, "docs": docs, "store": store, "tmp": tmp_path,
               "project": store.get_project(report.project_id), "import": report}


def reload_tree(env) -> tree.DocTree:
    return tree.load(env["repo"], env["docs"])


def _finish_docs(repo, docs) -> None:
    """Replace scaffolded placeholders, regenerate interface blocks and the index (as `build_demo` does)."""
    from nai.docs import ops

    replace_todos(docs)
    loaded = tree.load(repo, docs)
    for unit in loaded.walk():
        ops.sync_unit(loaded, unit)
    (docs / "INDEX.md").write_text(index.render(loaded), encoding="utf-8")


def run(env, **kwargs) -> impact.ImpactReport:
    return impact.plan(reload_tree(env), env["store"], env["project"], **kwargs)


# --------------------------------------------------------------------------- changed units
def test_no_change_reports_nothing(project) -> None:
    report = run(project)

    assert report.ok
    assert report.changed == [] and report.affected == [] and report.tasks == []
    assert report.base.startswith("ingested at ")
    assert project["import"].commit.startswith(report.base.split()[-1])


def test_prose_edit_does_not_ripple(project) -> None:
    append_body(project["docs"] / "app" / "core" / "functional.md", "\nOne more prose sentence.\n")

    report = run(project)

    assert [(c.unit, c.kinds) for c in report.changed] == [("demo.app.core", ["functional"])]
    assert report.changed[0].interface_changed is False
    assert report.affected == []
    assert [t.unit for t in report.tasks] == ["demo.app.core"]
    assert report.tasks[0].changing_interface is False
    assert report.tasks[0].pack_tokens > 0


def test_interface_edit_ripples_through_dependents(project) -> None:
    append_body(project["docs"] / "app" / "core" / "interface.md", "\n- normalize is now strict.\n")

    report = run(project)

    changed = {c.unit: c for c in report.changed}
    assert changed["demo.app.core"].interface_changed is True
    affected = {a.unit: a for a in report.affected}
    assert affected["demo.app.runner"].reason == "dependency-interface"
    assert affected["demo.app.runner"].via == "demo.app.core"
    # The changed unit's own task loads its callers; the dependent's task does not.
    tasks = {t.unit: t for t in report.tasks}
    assert tasks["demo.app.core"].changing_interface is True
    assert tasks["demo.app.runner"].changing_interface is False
    assert set(tasks) == {"demo.app.core", "demo.app.runner"}


def test_ancestor_interface_edit_lists_its_children(project) -> None:
    append_body(project["docs"] / "app" / "interface.md", "\nThe application exports run().\n")

    report = run(project)

    assert [c.unit for c in report.changed] == ["demo.app"]
    reasons = {a.unit: (a.reason, a.via) for a in report.affected}
    assert reasons["demo.app.core"] == ("parent-interface", "demo.app")
    assert reasons["demo.app.runner"] == ("parent-interface", "demo.app")


def test_ancestor_prose_edit_is_a_change_rule_violation(project) -> None:
    append_body(project["docs"] / "app" / "functional.md", "\nA fact that belongs to a component.\n")

    report = run(project)

    assert [v.unit for v in report.violations] == ["demo.app"]
    assert report.violations[0].kinds == ["functional"]
    assert "demo.app.core" in report.violations[0].message


def test_project_brief_edit_is_not_a_violation(project) -> None:
    """The project unit owns the brief by definition, even though it has children."""
    append_body(project["docs"] / "functional.md", "\nA new goal.\n")

    report = run(project)

    assert [c.unit for c in report.changed] == ["demo"]
    assert report.violations == []


def test_new_unit_is_changed_and_removed_unit_is_listed(project) -> None:
    docs = project["docs"]
    # A unit that was never ingested.
    from nai.docs import ops

    ops.scaffold(project["repo"], docs, "demo.app.extra", level="component", title="Extra",
                 parent="demo.app", parent_dir=docs / "app")
    # A unit whose docs disappeared from the tree.
    for name in ("functional.md", "design.md", "interface.md"):
        (docs / "app" / "runner" / name).unlink()

    report = run(project)

    assert [c.unit for c in report.changed] == ["demo.app.extra"]
    assert report.changed[0].is_new is True
    assert report.removed == ["demo.app.runner"]
    assert "demo.app.extra" in {t.unit for t in report.tasks}


def test_caller_outside_the_dependency_edges_is_added(project) -> None:
    """`uses` can cross subtrees, where a store dependency (siblings only) cannot go."""
    docs = project["docs"]
    repo = project["repo"]
    pkg = repo / "pkg"
    (pkg / "other.py").write_text('"""Other app."""\n\nfrom pkg.core import normalize\n\n\n'
                                  'def run(text: str) -> str:\n    return normalize(text)\n', encoding="utf-8")
    from nai.docs import ops

    ops.scaffold(repo, docs, "demo.lib", level="application", title="Library", parent="demo",
                 parent_dir=docs)
    ops.scaffold(repo, docs, "demo.lib.tool", level="component", title="Tool", parent="demo.lib",
                 parent_dir=docs / "lib", code_paths=["pkg/other.py"])
    edit_frontmatter(docs / "lib" / "interface.md", status="unverified")
    edit_frontmatter(docs / "lib" / "tool" / "interface.md", uses=["demo.app.core"])
    _finish_docs(repo, docs)
    commit(repo, "add a second application")
    with Store(project["tmp"] / "state" / "two.sqlite3") as store:
        assert ingest.import_repo(store, repo, output_root=project["tmp"] / "out").ok
        append_body(docs / "app" / "core" / "interface.md", "\n- core changed.\n")
        report = impact.plan(tree.load(repo, docs), store, store.list_projects()[0])

    callers = [a for a in report.affected if a.reason == "caller"]
    assert [a.unit for a in callers] == ["demo.lib.tool"]
    assert callers[0].via == "demo.app.core"


def test_requirements_and_pack_tokens_come_from_the_docs(project) -> None:
    append_body(project["docs"] / "app" / "core" / "functional.md",
                "\n## Requirements\n\n- **DEMO-1** Normalises text.\n- **DEMO-2** Counts things.\n")

    report = run(project)

    task = report.tasks[0]
    assert task.requirements == [{"id": "DEMO-1", "text": "Normalises text."},
                                 {"id": "DEMO-2", "text": "Counts things."}]
    assert task.pack_tokens == _pack_tokens(project, "demo.app.core", changing_interface=False)


def _pack_tokens(env, unit_id: str, *, changing_interface: bool) -> int:
    from nai.docs import pack

    return pack.build(reload_tree(env), unit_id, changing_interface=changing_interface).tokens


def test_external_link_is_carried_and_nothing_else(project) -> None:
    append_body(project["docs"] / "app" / "core" / "functional.md", "\nMore.\n")

    report = run(project, external_link="https://example.test/issues/7")

    task = report.tasks[0]
    assert task.external_link == "https://example.test/issues/7"
    assert set(task.to_dict()) == {"unit", "node_id", "level", "title", "reason", "requirements",
                                   "pack_tokens", "changing_interface", "external_link"}


# --------------------------------------------------------------------------- revisions
def test_revision_target_compares_with_the_ingested_state(project) -> None:
    first = git(project["repo"], "rev-parse", "HEAD")
    append_body(project["docs"] / "app" / "core" / "functional.md", "\nA later sentence.\n")
    commit(project["repo"], "later")

    at_first = run_at(project, first)
    at_head = run_at(project, "HEAD")

    assert at_first.changed == []                       # the ingested state is that commit
    assert [c.unit for c in at_head.changed] == ["demo.app.core"]


def run_at(env, rev: str) -> impact.ImpactReport:
    """What the CLI does for `nai docs impact <rev>`: load the docs at that commit, then plan."""
    from nai.docs import gitsafe

    sha = gitsafe.resolve_revision(env["repo"], rev)
    files = gitsafe.docs_at(env["repo"], sha, "docs/units")
    return impact.plan(tree.load_files(env["repo"], env["docs"], files), env["store"], env["project"],
                       target=rev)


def test_docs_at_reads_object_content_without_checking_out(project) -> None:
    from nai.docs import gitsafe

    head = git(project["repo"], "rev-parse", "HEAD")
    files = gitsafe.docs_at(project["repo"], head, "docs/units")

    assert "docs/units/functional.md" in files
    assert files["docs/units/functional.md"].startswith("+++")
    assert gitsafe.resolve_revision(project["repo"], "HEAD") == head


def test_revision_is_refused_when_option_like(project) -> None:
    from nai.docs import gitsafe

    with pytest.raises(Exception, match="invalid revision"):
        gitsafe.resolve_revision(project["repo"], "--all")
    with pytest.raises(Exception, match="not a commit"):
        gitsafe.resolve_revision(project["repo"], "no-such-branch")


def test_revision_tree_matches_the_working_tree_at_that_revision(project) -> None:
    from nai.docs import gitsafe

    head = git(project["repo"], "rev-parse", "HEAD")
    files = gitsafe.docs_at(project["repo"], head, "docs/units")
    loaded = tree.load_files(project["repo"], project["docs"], files)

    assert loaded.root_id == "demo"
    assert sorted(loaded.units) == sorted(reload_tree(project).units)


# --------------------------------------------------------------------------- the request proposal
class _StubClient:
    """Records the chat call and answers with a fixed JSON object."""

    def __init__(self, answer: dict) -> None:
        self.answer, self.calls = answer, []

    def chat(self, role, messages, **kwargs):
        from types import SimpleNamespace

        self.calls.append({"role": role, "messages": messages, "kwargs": kwargs})
        return SimpleNamespace(message=SimpleNamespace(content=json.dumps(self.answer)))


def test_request_proposal_is_schema_validated_and_only_sees_the_index(project) -> None:
    client = _StubClient({"units": ["demo.app.core", "not.a.unit"], "reason": "core work"})

    report = run(project, request="normalise text more strictly", client=client)

    assert report.proposal == ["demo.app.core"]
    assert any("not.a.unit" in n for n in report.notes)
    call = client.calls[0]
    assert call["role"] == "reasoner"
    body = call["messages"][-1]["content"]
    assert index.render(reload_tree(project)).strip() in body
    assert "normalise text more strictly" in body
    # Only INDEX.md and the request travel: no unit doc bodies.
    assert "core helpers" not in body.lower()
    assert body.count("<<<NAI-DATA") == 2


def test_request_proposal_is_proposed_not_applied(project) -> None:
    """A proposed unit is a task for the owner; the store is untouched and the report says so."""
    before = project["store"].get_node(project["store"].list_all_nodes(project["project"]["id"])[1]["id"])
    client = _StubClient({"units": ["demo.app.runner"]})

    report = run(project, request="make the runner retry", client=client)

    assert [t.unit for t in report.tasks] == ["demo.app.runner"]
    assert report.tasks[0].reason == "requested"
    assert report.changed == []
    after = project["store"].get_node(before["id"])
    assert after["content_hash"] == before["content_hash"]
    assert after["status"] == before["status"]


def test_request_without_a_client_is_an_error(project) -> None:
    report = run(project, request="anything")

    assert report.ok is False
    assert "model client" in report.errors[0]


def test_request_prompt_is_versioned() -> None:
    prompt = promptstore.get("docs_impact_request")

    assert prompt.id.startswith("docs_impact_request@")
    assert "index" in prompt.text.lower()


# --------------------------------------------------------------------------- read-only
def test_the_report_writes_nothing(project) -> None:
    pid = project["project"]["id"]
    store = project["store"]
    before = {n["id"]: (n["content_hash"], n["status"]) for n in store.list_all_nodes(pid)}
    events = len(store.list_events(pid))
    append_body(project["docs"] / "app" / "core" / "interface.md", "\n- changed.\n")

    run(project)

    after = {n["id"]: (n["content_hash"], n["status"]) for n in store.list_all_nodes(pid)}
    assert after == before
    assert len(store.list_events(pid)) == events


def test_preview_reports_the_hashes_the_writer_would_set(project) -> None:
    store = project["store"]
    pid = project["project"]["id"]
    node = store.node_by_doc_id(pid, "demo.app.core")
    append_body(project["docs"] / "app" / "core" / "interface.md", "\n- changed.\n")
    unit = reload_tree(project).units["demo.app.core"]

    preview = store.project_hash_preview(pid, {node["id"]: impact._override(unit, ["interface"])})

    assert node["id"] in preview
    assert preview[node["id"]]["old"] == node["content_hash"]
    assert preview[node["id"]]["new"] != node["content_hash"]
    # And the real writer agrees.
    store.update_node_contract(node["id"], impact._override(unit, ["interface"])["contract"])
    assert store.get_node(node["id"])["content_hash"] == preview[node["id"]]["new"]


# --------------------------------------------------------------------------- CLI
def test_cli_prints_a_table(project, capsys) -> None:
    append_body(project["docs"] / "app" / "core" / "functional.md", "\nMore prose.\n")

    code = cli.docs_main(["--repo", str(project["repo"]), "impact", "--db",
                          str(project["tmp"] / "state" / "nai.sqlite3"), "--working-tree"])

    out = capsys.readouterr().out
    assert code == 0
    assert "changed units" in out
    assert "demo.app.core" in out
    assert "tasks (1," in out


def test_cli_json_and_strict(project, capsys) -> None:
    append_body(project["docs"] / "app" / "functional.md", "\nA misplaceable fact.\n")
    base = ["--repo", str(project["repo"]), "impact", "--db",
            str(project["tmp"] / "state" / "nai.sqlite3"), "--working-tree"]

    assert cli.docs_main(base + ["--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["violations"][0]["unit"] == "demo.app"
    assert payload["target"] == "working tree"

    assert cli.docs_main(base + ["--strict"]) == 1


def test_cli_needs_a_store(project, tmp_path, capsys) -> None:
    code = cli.docs_main(["--repo", str(project["repo"]), "impact", "--db", str(tmp_path / "nope.sqlite3")])

    assert code == 1
    assert "no store at" in capsys.readouterr().err


def test_cli_needs_a_project(project, tmp_path, capsys) -> None:
    other = tmp_path / "elsewhere"
    other.mkdir()
    build_demo(other)

    code = cli.docs_main(["--repo", str(other), "impact", "--db",
                          str(project["tmp"] / "state" / "nai.sqlite3")])

    assert code == 1
    assert "no N-AI project is backed by" in capsys.readouterr().err


def test_cli_refuses_a_revision_and_the_working_tree(project, capsys) -> None:
    code = cli.docs_main(["--repo", str(project["repo"]), "impact", "--db",
                          str(project["tmp"] / "state" / "nai.sqlite3"), "HEAD", "--working-tree"])

    assert code == 1
    assert "not both" in capsys.readouterr().err


def test_cli_revision(project, capsys) -> None:
    first = git(project["repo"], "rev-parse", "HEAD")
    append_body(project["docs"] / "app" / "core" / "functional.md", "\nLater.\n")
    commit(project["repo"], "later")

    code = cli.docs_main(["--repo", str(project["repo"]), "impact", "--db",
                          str(project["tmp"] / "state" / "nai.sqlite3"), first])

    assert code == 0
    assert "changed units: none" in capsys.readouterr().out


# --------------------------------------------------------------------------- doc-kind diffs
def test_diff_kinds_detects_a_doc_the_unit_no_longer_has() -> None:
    stored = {"functional": "a", "design": "b", "interface": "c", "decisions": "d"}
    current = {"functional": "a", "design": "b", "interface": "c"}

    assert impact._diff_kinds(stored, current, "") == ["decisions"]


def test_diff_kinds_ignores_the_project_keys_of_a_single_app_root() -> None:
    """A single-app root holds `project.*` keys for its project unit; they are not kinds of its own."""
    stored = {"functional": "a", "project.functional": "x", "project.design": "y"}
    current = {"functional": "a"}

    assert impact._diff_kinds(stored, current, "") == []
    # Compared as the project unit, the same keys are ordinary kinds: "design" disappeared.
    assert impact._diff_kinds(stored, {"functional": "x"}, "project.") == ["design"]


def test_diff_kinds_compares_the_prefixed_keys_for_a_project_unit() -> None:
    stored = {"functional": "a", "project.functional": "old"}
    current = {"functional": "a", "design": "n"}

    assert impact._diff_kinds(stored, current, "project.") == ["design", "functional"]


def test_request_failure_is_an_error_but_the_report_survives(project) -> None:
    class Broken:
        def chat(self, role, messages, **kwargs):
            raise ConnectionError("no model server")

    append_body(project["docs"] / "app" / "core" / "functional.md", "\nMore prose.\n")

    report = run(project, request="anything", client=Broken())

    assert [c.unit for c in report.changed] == ["demo.app.core"]      # the deterministic part still ran
    assert report.ok is False
    assert "not understood" in report.errors[0]
