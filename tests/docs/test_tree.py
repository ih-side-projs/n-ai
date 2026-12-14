"""Docs-tree loading: valid trees, ancestors/subtree/callers, and error findings (design sections 2, 9)."""
from __future__ import annotations

from pathlib import Path

import pytest

from nai.docs import frontmatter, tree
from nai.docs.model import DocsConfig


def _write_doc(path: Path, *, doc: str, unit_id: str, parent: str, level: str, title: str = "Title",
               uses: list[str] | None = None, body: str = "Body prose.\n") -> None:
    meta: dict[str, object] = {
        "format_version": 1,
        "id": unit_id,
        "parent": parent,
        "level": level,
        "doc": doc,
        "status": "reviewed",
    }
    if doc == "functional":
        meta["title"] = title
        meta["code_paths"] = []
    if doc == "interface":
        meta["uses"] = uses or []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(frontmatter.render(meta) + body, encoding="utf-8")


def make_unit(directory: Path, *, unit_id: str, parent: str, level: str, title: str = "Title",
              uses: list[str] | None = None, docs: tuple[str, ...] = ("functional", "design", "interface")) -> None:
    for doc in docs:
        _write_doc(directory / f"{doc}.md", doc=doc, unit_id=unit_id, parent=parent, level=level,
                   title=title, uses=uses)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return tmp_path


def _errors(tr: tree.DocTree) -> list[tree.Finding]:
    return [f for f in tr.findings if f.level == "error"]


def _warnings(tr: tree.DocTree) -> list[tree.Finding]:
    return [f for f in tr.findings if f.level == "warning"]


def _three_level_tree(repo: Path) -> Path:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    make_unit(docs / "app", unit_id="proj.app", parent="proj", level="application")
    make_unit(docs / "app" / "comp", unit_id="proj.app.comp", parent="proj.app", level="component")
    return docs


# -- valid trees --------------------------------------------------------------------------------
def test_valid_tree_walk_order(repo: Path) -> None:
    docs = _three_level_tree(repo)
    tr = tree.load(repo, docs)
    assert _errors(tr) == []
    assert tr.root_id == "proj"
    assert set(tr.units) == {"proj", "proj.app", "proj.app.comp"}
    assert [u.id for u in tr.walk()] == ["proj", "proj.app", "proj.app.comp"]


def test_valid_tree_walk_children_sorted(repo: Path) -> None:
    docs = _three_level_tree(repo)
    make_unit(docs / "aaa", unit_id="proj.aaa", parent="proj", level="application")
    tr = tree.load(repo, docs)
    assert [u.id for u in tr.walk()] == ["proj", "proj.aaa", "proj.app", "proj.app.comp"]


def test_ancestors_root_first_and_depth(repo: Path) -> None:
    docs = _three_level_tree(repo)
    tr = tree.load(repo, docs)
    assert [u.id for u in tr.ancestors("proj.app.comp")] == ["proj", "proj.app"]
    assert tr.ancestors("proj") == []
    assert [tr.depth(u) for u in ("proj", "proj.app", "proj.app.comp")] == [0, 1, 2]


def test_subtree(repo: Path) -> None:
    docs = _three_level_tree(repo)
    tr = tree.load(repo, docs)
    assert tr.subtree("proj") == {"proj", "proj.app", "proj.app.comp"}
    assert tr.subtree("proj.app.comp") == {"proj.app.comp"}


def test_callers(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    make_unit(docs / "a", unit_id="proj.a", parent="proj", level="application", uses=["proj.b", "proj"])
    make_unit(docs / "b", unit_id="proj.b", parent="proj", level="application")
    tr = tree.load(repo, docs)
    assert tr.callers("proj.b") == ["proj.a"]
    assert tr.callers("proj") == ["proj.a"]
    assert tr.callers("proj.a") == []


# -- errors -------------------------------------------------------------------------------------
def test_missing_required_doc_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project", docs=("functional", "design"))
    tr = tree.load(repo, docs)
    assert any("missing docs" in f.message and "interface.md" in f.message for f in _errors(tr))


def test_duplicate_id_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    make_unit(docs / "a", unit_id="dup", parent="proj", level="application")
    make_unit(docs / "b", unit_id="dup", parent="proj", level="application")
    tr = tree.load(repo, docs)
    assert any("duplicate id" in f.message for f in _errors(tr))


def test_invalid_id_is_error(repo: Path) -> None:
    for bad_id in ("Bad_Id", "Upper", "has space", "a..b", "-lead"):
        docs = repo / "docs" / "units"
        make_unit(docs, unit_id="proj", parent="", level="project")
        make_unit(docs / "a", unit_id=bad_id, parent="proj", level="application")
        assert any("invalid id" in f.message for f in _errors(tree.load(repo, docs))), bad_id


def test_two_projects_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="one", parent="", level="project")
    make_unit(docs / "two", unit_id="two", parent="", level="project")
    tr = tree.load(repo, docs)
    assert any("expected exactly one project unit" in f.message for f in _errors(tr))


def test_project_not_in_docs_root_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs / "sub", unit_id="proj", parent="", level="project")
    tr = tree.load(repo, docs)
    assert any("docs must sit directly in the docs root" in f.message for f in _errors(tr))


def test_unknown_parent_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    make_unit(docs / "a", unit_id="proj.a", parent="ghost", level="application")
    tr = tree.load(repo, docs)
    assert any("does not exist" in f.message for f in _errors(tr))


def test_wrong_level_nesting_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    make_unit(docs / "c", unit_id="proj.c", parent="proj", level="component")
    assert any("cannot be a child of a project" in f.message for f in _errors(tree.load(repo, docs)))
    make_unit(docs / "a", unit_id="proj.a", parent="proj", level="application")
    make_unit(docs / "a" / "b", unit_id="proj.a.b", parent="proj.a", level="application")
    assert any("cannot be a child of a application" in f.message for f in _errors(tree.load(repo, docs)))


def test_child_not_direct_subdir_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    make_unit(docs / "x" / "a", unit_id="proj.a", parent="proj", level="application")
    tr = tree.load(repo, docs)
    assert any("direct subdirectory" in f.message for f in _errors(tr))


def test_inconsistent_id_across_unit_docs_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    make_unit(docs / "a", unit_id="proj.a", parent="proj", level="application")
    _write_doc(docs / "a" / "design.md", doc="design", unit_id="other.id", parent="proj", level="application")
    tr = tree.load(repo, docs)
    assert any("differs from the unit's other docs" in f.message for f in _errors(tr))


def test_symlinked_dir_not_descended(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    outside = repo / "outside"
    make_unit(outside / "u", unit_id="outside.unit", parent="proj", level="application")
    (docs / "link").symlink_to(outside / "u", target_is_directory=True)
    tr = tree.load(repo, docs)
    assert "outside.unit" not in tr.units
    assert any("symlinks are not allowed" in f.message for f in _errors(tr))


def test_stray_notes_md_is_warning(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    (docs / "notes.md").write_text("# notes\n", encoding="utf-8")
    tr = tree.load(repo, docs)
    assert _errors(tr) == []
    assert any(f.level == "warning" and "not a unit doc" in f.message for f in tr.findings)
    assert "notes" not in tr.units


def test_docs_root_outside_repo_is_error(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    outside = tmp_path_factory.mktemp("external-docs")
    make_unit(outside, unit_id="proj", parent="", level="project")
    tr = tree.load(repo, outside)
    assert any("outside the repository" in f.message for f in _errors(tr))


def test_oversized_doc_is_error(repo: Path) -> None:
    docs = repo / "docs" / "units"
    make_unit(docs, unit_id="proj", parent="", level="project")
    big = frontmatter.render({
        "format_version": 1, "id": "proj", "parent": "", "level": "project",
        "doc": "functional", "status": "reviewed", "title": "T", "code_paths": [],
    }) + "x" * (257 * 1024)
    (docs / "functional.md").write_text(big, encoding="utf-8")
    tr = tree.load(repo, docs)
    assert any("larger than 256 KiB" in f.message for f in _errors(tr))


# -- find_docs_root -----------------------------------------------------------------------------
def test_find_docs_root_default_order_and_absent(repo: Path) -> None:
    (repo / "other").mkdir()
    assert tree.find_docs_root(repo) is None
    (repo / "specs").mkdir()
    assert tree.find_docs_root(repo) == (repo / "specs").resolve()
    (repo / "docs" / "units").mkdir(parents=True)
    assert tree.find_docs_root(repo) == (repo / "docs" / "units").resolve()


def test_find_docs_root_explicit_relative_and_absolute(repo: Path) -> None:
    custom = repo / "custom"
    custom.mkdir()
    assert tree.find_docs_root(repo, "custom") == custom.resolve()
    assert tree.find_docs_root(repo, custom) == custom.resolve()


# -- nai-docs.toml ------------------------------------------------------------------------------
def _config(repo: Path, text: str) -> DocsConfig:
    root = repo / "docs" / "units"
    root.mkdir(parents=True, exist_ok=True)
    (root / "nai-docs.toml").write_text(text, encoding="utf-8")
    return DocsConfig.load(root)


def test_config_caps_and_unknown_keys(repo: Path) -> None:
    cfg = _config(repo, 'caps = { "component.functional" = 123 }\n')
    assert cfg.caps[("component", "functional")] == 123
    assert cfg.caps[("project", "functional")] == 600  # untouched default
    with pytest.raises(Exception, match="unknown keys"):
        _config(repo, "bogus = 1\n")


def test_config_requirement_prefixes_validated(repo: Path) -> None:
    with pytest.raises(Exception, match="requirement prefix"):
        _config(repo, '[requirements]\nprefixes = ["(a+)+"]\n')
    cfg = _config(repo, '[requirements]\nprefixes = ["STO-", "X"]\n')
    assert cfg.requirement_prefixes == ["STO-", "X"]


def test_config_requirement_regex_matches_valid_ids(repo: Path) -> None:
    pattern = _config(repo, '[requirements]\nprefixes = ["STO-", "X"]\n').requirement_regex()
    assert pattern is not None
    assert pattern.search("STO-3")
    assert pattern.search("X9")
    assert not pattern.search("XSTO-3")
    assert _config(repo, "").requirement_regex() is None


def test_config_requirement_regex_rejects_lowercase_suffix(repo: Path) -> None:
    pattern = _config(repo, '[requirements]\nprefixes = ["STO-"]\n').requirement_regex()
    assert pattern is not None
    assert not pattern.search("STO-3x")
