"""Fixtures for the unit-docs tests.

A tiny deterministic demo repository is built in ``tmp_path``: two Python modules and a docs tree
(project ``demo`` -> application ``demo.app`` -> components ``demo.app.core`` and ``demo.app.runner``).
Everything is created through the public ``nai.docs`` API, so the fixture doubles as an integration
check of ``scaffold``/``sync``/``index``.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from nai.docs import cli, frontmatter, index, ops, tree

CORE_SOURCE = '''"""Core helpers for the demo application."""


def normalize(text: str) -> str:
    """Strip and lower-case text."""
    return text.strip().lower()


class Counter:
    """Counts things."""

    def __init__(self) -> int:
        self.value = 0

    def count(self) -> int:
        """Increment and return the count."""
        self.value += 1
        return self.value

    def _secret(self) -> int:
        return 42
'''

APP_SOURCE = '''"""The demo application's entry point."""

from pkg.core import normalize


def run(text: str) -> str:
    """Normalise the text through the core helper."""
    return normalize(text)
'''

TODO_SENTENCE = "This unit is filled in with a short real sentence describing its purpose."

_NAI_ENV = (
    "NAI_STATE_DIR",
    "NAI_DB_PATH",
    "NAI_WEB_HOST",
    "NAI_WEB_PORT",
    "NAI_WEB_TOKEN",
    "NAI_OUTPUT_ROOTS",
    "NAI_RUNNER_STATUS_FILE",
    "NAI_LLAMA_SWAP_URL",
    "NAI_LLAMA_SWAP_KEY",
)


@pytest.fixture(autouse=True)
def _clear_nai_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests offline and independent of a live service's environment."""
    for name in _NAI_ENV:
        monkeypatch.delenv(name, raising=False)


# --------------------------------------------------------------------------- helpers
def replace_todos(docs_root: Path) -> None:
    """Replace every scaffolded ``<!-- nai:todo ... -->`` placeholder with a real sentence."""
    for path in sorted(docs_root.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        new = re.sub(r"<!-- nai:todo.*?-->", TODO_SENTENCE, text, flags=re.S)
        if new != text:
            path.write_text(new, encoding="utf-8")


def edit_frontmatter(path: Path, **changes: object) -> dict[str, object]:
    """Parse a doc, merge scalar/list changes into its frontmatter and rewrite it."""
    meta, body = frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc=path.stem)
    meta = dict(meta)
    meta.update(changes)
    path.write_text(frontmatter.render(meta) + body, encoding="utf-8")
    return meta


def append_body(path: Path, text: str) -> None:
    """Append *text* to a doc's body, leaving its frontmatter untouched."""
    meta, body = frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc=path.stem)
    path.write_text(frontmatter.render(meta) + body + text, encoding="utf-8")


def write_config(docs_root: Path, text: str) -> None:
    (docs_root / "nai-docs.toml").write_text(text, encoding="utf-8")


def build_demo(repo: Path, *, language: str | None = "python") -> Path:
    """Create the demo repo and docs tree under *repo*; return the docs root."""
    pkg = repo / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "core.py").write_text(CORE_SOURCE, encoding="utf-8")
    (pkg / "app.py").write_text(APP_SOURCE, encoding="utf-8")

    docs = repo / "docs" / "units"
    docs.mkdir(parents=True)
    ops.scaffold(repo, docs, "demo", level="project", title="Demo project", language=language)
    ops.scaffold(repo, docs, "demo.app", level="application", title="Demo application",
                 parent="demo", parent_dir=docs, language=language)
    ops.scaffold(repo, docs, "demo.app.core", level="component", title="Core",
                 parent="demo.app", parent_dir=docs / "app", code_paths=["pkg/core.py"])
    ops.scaffold(repo, docs, "demo.app.runner", level="component", title="Runner",
                 parent="demo.app", parent_dir=docs / "app", code_paths=["pkg/app.py::run"])

    replace_todos(docs)
    # Project and application interfaces have no machine block of their own.
    edit_frontmatter(docs / "interface.md", status="unverified")
    edit_frontmatter(docs / "app" / "interface.md", status="unverified")
    # The runner calls into the core component.
    edit_frontmatter(docs / "app" / "runner" / "interface.md", uses=["demo.app.core"])

    loaded = tree.load(repo, docs)
    for unit in loaded.walk():
        ops.sync_unit(loaded, unit)
    (docs / "INDEX.md").write_text(index.render(loaded), encoding="utf-8")
    return docs


def load_tree(repo: Path, docs_root: Path) -> tree.DocTree:
    return tree.load(repo, docs_root)


def ack_all(repo: Path, docs_root: Path) -> list[Path]:
    loaded = load_tree(repo, docs_root)
    written: list[Path] = []
    for unit in loaded.walk():
        written.extend(ops.ack_unit(loaded, unit))
    return written


def findings_for(loaded: tree.DocTree, *, regenerate: bool = True):
    from nai.docs import check

    return check.check(loaded, regenerate=regenerate)


# --------------------------------------------------------------------------- fixtures
@pytest.fixture
def demo_repo(tmp_path: Path) -> Path:
    """A repository whose docs pass ``nai docs check`` with 0 errors and 0 warnings."""
    build_demo(tmp_path)
    return tmp_path


@pytest.fixture
def demo_docs(demo_repo: Path) -> Path:
    return demo_repo / "docs" / "units"


@pytest.fixture
def reload_tree(demo_repo: Path, demo_docs: Path):
    """A callable returning a freshly loaded tree (call it after mutating docs or code)."""
    return lambda: load_tree(demo_repo, demo_docs)


@pytest.fixture
def demo_tree(reload_tree):
    return reload_tree()


@pytest.fixture
def run_docs():
    """Call ``nai.docs.cli.docs_main`` in-process with an argv list."""
    return lambda argv: cli.docs_main(argv)
