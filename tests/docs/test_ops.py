"""``nai docs ops``: sync, ack and scaffold write operations (design sections 3, 5, 7)."""
from __future__ import annotations

from pathlib import Path

import pytest

from nai.docs import frontmatter, ops, tree
from nai.docs.model import DocsError

from .conftest import ack_all, load_tree

# --------------------------------------------------------------------------- sync


def _add_core_function(repo: Path) -> None:
    core = repo / "pkg" / "core.py"
    core.write_text(
        core.read_text(encoding="utf-8") + '\n\ndef slugify(text: str) -> str:\n    """Make a slug."""\n'
        '    return text.lower().replace(" ", "-")\n',
        encoding="utf-8",
    )


def test_sync_regenerates_a_stale_block(demo_repo, demo_docs, reload_tree):
    _add_core_function(demo_repo)
    loaded = reload_tree()
    assert ops.sync_unit(loaded, loaded.units["demo.app.core"]) is True
    text = (demo_docs / "app" / "core" / "interface.md").read_text(encoding="utf-8")
    assert "def slugify(" in text


def test_sync_leaves_frontmatter_bytes_untouched(demo_repo, demo_docs, reload_tree):
    path = demo_docs / "app" / "core" / "interface.md"
    # Rewrite the frontmatter in an unusual order/spacing that canonical rendering would change.
    meta, body = frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc="interface")
    custom_fm = (
        "+++\n"
        'id = "demo.app.core"\n'
        f'format_version = {meta["format_version"]}\n'
        'parent = "demo.app"\n'
        'level = "component"\n'
        'doc = "interface"\n'
        'status = "unreviewed"\n'
        f'interface_source = "{meta["interface_source"]}"\n'
        "+++\n"
    )
    path.write_text(custom_fm + body, encoding="utf-8")
    before = path.read_bytes()[: len(custom_fm.encode())]

    _add_core_function(demo_repo)
    loaded = reload_tree()
    ops.sync_unit(loaded, loaded.units["demo.app.core"])

    after = path.read_bytes()[: len(custom_fm.encode())]
    assert after == before


def test_sync_is_idempotent(demo_repo, demo_docs, reload_tree):
    loaded = reload_tree()
    unit = loaded.units["demo.app.core"]
    first = ops.sync_unit(loaded, unit)
    assert first is False  # the fixture is already in sync
    before = (demo_docs / "app" / "core" / "interface.md").read_bytes()
    second = ops.sync_unit(loaded, unit)
    assert second is False
    assert (demo_docs / "app" / "core" / "interface.md").read_bytes() == before


def test_sync_returns_false_when_already_in_sync(demo_tree):
    for unit in demo_tree.walk():
        assert ops.sync_unit(demo_tree, unit) is False


def test_sync_skips_unverified_interface(demo_repo, demo_docs):
    loaded = load_tree(demo_repo, demo_docs)
    # The project interface is unverified and has no blocks; sync is a no-op.
    assert ops.sync_unit(loaded, loaded.units["demo"]) is False


# --------------------------------------------------------------------------- ack


def test_ack_refuses_when_interface_blocks_are_out_of_date(demo_repo, demo_docs, reload_tree):
    _add_core_function(demo_repo)
    loaded = reload_tree()
    with pytest.raises(DocsError, match="do not match the code"):
        ops.ack_unit(loaded, loaded.units["demo.app.core"])


def test_ack_writes_hashes(demo_repo, demo_docs, reload_tree):
    loaded = reload_tree()
    written = ops.ack_unit(loaded, loaded.units["demo.app.core"])
    assert written
    meta, _body = frontmatter.parse(
        (demo_docs / "app" / "core" / "functional.md").read_text(encoding="utf-8"), expected_doc="functional"
    )
    assert meta["hashes"]["doc"].startswith("sha256:")
    assert meta["hashes"]["code"].startswith("sha256:")


def test_second_ack_writes_nothing(demo_repo, demo_docs, reload_tree):
    loaded = reload_tree()
    first = ops.ack_unit(loaded, loaded.units["demo.app.core"])
    assert first
    reloaded = reload_tree()
    second = ops.ack_unit(reloaded, reloaded.units["demo.app.core"])
    assert second == []


def test_ack_all_then_staleness_is_clean(demo_repo, demo_docs):
    ack_all(demo_repo, demo_docs)
    loaded = load_tree(demo_repo, demo_docs)
    from nai.docs import check as checks

    findings = checks.check(loaded)
    assert not any("since the last ack" in f.message for f in findings), findings


def test_ack_records_the_code_hash_of_the_pointers(demo_repo, demo_docs, reload_tree):
    loaded = reload_tree()
    for unit in loaded.walk():
        ops.ack_unit(loaded, unit)
    runner_meta, _ = frontmatter.parse(
        (demo_docs / "app" / "runner" / "functional.md").read_text(encoding="utf-8"), expected_doc="functional"
    )
    core_meta, _ = frontmatter.parse(
        (demo_docs / "app" / "core" / "functional.md").read_text(encoding="utf-8"), expected_doc="functional"
    )
    # Different pointers hash different content.
    assert runner_meta["hashes"]["code"] != core_meta["hashes"]["code"]
    # Editing the function body changes only the runner's recorded code hash (it points at app.py::run).
    app = demo_repo / "pkg" / "app.py"
    app.write_text(app.read_text(encoding="utf-8").replace("return normalize(text)", "return normalize(text) + '!'"),
                   encoding="utf-8")
    edited = load_tree(demo_repo, demo_docs)
    from nai.docs import pointers

    assert pointers.code_hash(demo_repo, edited.units["demo.app.runner"].code_paths) != runner_meta["hashes"]["code"]
    assert pointers.code_hash(demo_repo, edited.units["demo.app.core"].code_paths) == core_meta["hashes"]["code"]


# --------------------------------------------------------------------------- scaffold


def _scaffold(repo: Path, docs: Path, unit_id: str, **kw):
    return ops.scaffold(repo, docs, unit_id, **kw)


def test_scaffold_refuses_an_existing_unit(demo_repo, demo_docs):
    with pytest.raises(DocsError, match="already holds unit docs"):
        _scaffold(demo_repo, demo_docs / "app" / "core", "demo.app.core", level="component",
                  title="Dup", parent="demo.app", parent_dir=demo_docs / "app")


@pytest.mark.parametrize("bad_id", ["Demo.app", "demo..app", "-demo", "demo app", ""])
def test_scaffold_refuses_invalid_id(tmp_path, bad_id):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    with pytest.raises(DocsError, match="invalid id"):
        _scaffold(tmp_path, docs, bad_id, level="project", title="Bad")


def test_scaffold_refuses_project_with_parent(tmp_path):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    with pytest.raises(DocsError, match="project has no parent"):
        _scaffold(tmp_path, docs, "demo", level="project", title="Demo", parent="someone")


def test_scaffold_refuses_component_without_parent(tmp_path):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    with pytest.raises(DocsError, match="needs --parent"):
        _scaffold(tmp_path, docs, "demo.app.core", level="component", title="Core")


def test_scaffold_refuses_a_missing_parent(tmp_path):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    with pytest.raises(DocsError, match="not found"):
        _scaffold(tmp_path, docs, "demo.app.core", level="component", title="Core",
                  parent="demo", parent_dir=None)


@pytest.mark.parametrize("pointer", ["../outside.py", "/abs/path.py", "pkg/core.py::not a symbol", "pkg/**::Symbol"])
def test_scaffold_refuses_a_bad_pointer(tmp_path, pointer):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    with pytest.raises(DocsError):
        _scaffold(tmp_path, docs, "demo", level="project", title="Demo", code_paths=[pointer])


def test_scaffold_refuses_a_multiline_title(tmp_path):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    with pytest.raises(DocsError, match="one non-empty line"):
        _scaffold(tmp_path, docs, "demo", level="project", title="Demo\nproject")


def test_scaffold_refuses_a_blank_title(tmp_path):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    with pytest.raises(DocsError, match="one non-empty line"):
        _scaffold(tmp_path, docs, "demo", level="project", title="   ")


def test_scaffold_writes_unreviewed_docs(tmp_path):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    target = _scaffold(tmp_path, docs, "demo", level="project", title="Demo", language="python")
    assert target == docs
    for name in ("functional", "design", "interface"):
        meta, _body = frontmatter.parse((docs / f"{name}.md").read_text(encoding="utf-8"), expected_doc=name)
        assert meta["status"] == "unreviewed"
        assert meta["id"] == "demo"


def test_scaffold_adds_a_python_api_block_for_python_code(tmp_path):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    _scaffold(tmp_path, docs, "demo", level="project", title="Demo", code_paths=["pkg/core.py"])
    assert 'kind="python-api"' in (docs / "interface.md").read_text(encoding="utf-8")


def test_scaffold_output_is_deterministic(tmp_path):
    roots = []
    for name in ("a", "b"):
        repo = tmp_path / name
        docs = repo / "docs" / "units"
        docs.mkdir(parents=True)
        _scaffold(repo, docs, "demo", level="project", title="Demo", code_paths=["pkg/core.py"], language="python")
        _scaffold(repo, docs, "demo.app", level="application", title="Demo app", parent="demo",
                  parent_dir=docs, code_paths=["pkg/app.py"])
        roots.append(docs)
    files_a = sorted(p.relative_to(roots[0]) for p in roots[0].rglob("*.md"))
    files_b = sorted(p.relative_to(roots[1]) for p in roots[1].rglob("*.md"))
    assert files_a == files_b
    for rel in files_a:
        assert (roots[0] / rel).read_bytes() == (roots[1] / rel).read_bytes(), rel


def test_scaffolded_tree_loads_with_only_expected_findings(tmp_path):
    repo = tmp_path
    docs = repo / "docs" / "units"
    docs.mkdir(parents=True)
    _scaffold(repo, docs, "demo", level="project", title="Demo", language="python")
    loaded = tree.load(repo, docs)
    errors = [f for f in loaded.findings if f.level == "error"]
    assert errors == [], errors
