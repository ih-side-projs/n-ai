"""Code pointer parsing, confinement, symbol lookup and code hashes (design sections 3.3 and 9.4)."""
from __future__ import annotations

from pathlib import Path

import pytest

from nai.docs import pointers
from nai.docs.model import DocsError


# -- parse --------------------------------------------------------------------------------------
def test_parse_plain_path_and_glob() -> None:
    p = pointers.parse("a/b.py")
    assert (p.path, p.symbol, p.is_glob) == ("a/b.py", None, False)
    g = pointers.parse("a/**/*.py")
    assert (g.path, g.is_glob) == ("a/**/*.py", True)


def test_parse_symbol_forms() -> None:
    p = pointers.parse("a/b.py::Class.method")
    assert (p.path, p.symbol) == ("a/b.py", "Class.method")
    assert pointers.parse("a/b.py::func").symbol == "func"
    assert pointers.parse("  a/b.py  ").path == "a/b.py"


def test_parse_rejects_unsafe_paths() -> None:
    for raw in ["/abs/a.py", "../a.py", "a/../../b.py", "a\\b.py", "", "   ", "C:/a.py", "c:\\a.py"]:
        with pytest.raises(DocsError):
            pointers.parse(raw)


def test_parse_rejects_bad_symbol() -> None:
    for raw in ["a/**/*.py::func", "a/b.py::Class.*", "a/b.py::1bad", "a/b.py::", "a/b.py::Class.method!"]:
        with pytest.raises(DocsError):
            pointers.parse(raw)


# -- resolve ------------------------------------------------------------------------------------
def _write(path: Path, text: str = "x = 1\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_resolve_single_file(tmp_path: Path) -> None:
    target = _write(tmp_path / "pkg" / "a.py")
    assert pointers.resolve(tmp_path, pointers.parse("pkg/a.py")) == [target]


def test_resolve_missing_file_errors(tmp_path: Path) -> None:
    with pytest.raises(DocsError, match="no such file"):
        pointers.resolve(tmp_path, pointers.parse("pkg/missing.py"))


def test_resolve_glob_sorted(tmp_path: Path) -> None:
    for name in ("c.py", "a.py", "b.py"):
        _write(tmp_path / "pkg" / name)
    got = pointers.resolve(tmp_path, pointers.parse("pkg/*.py"))
    assert [p.name for p in got] == ["a.py", "b.py", "c.py"]


def test_resolve_glob_skips_non_files(tmp_path: Path) -> None:
    _write(tmp_path / "pkg" / "a.py")
    (tmp_path / "pkg" / "sub").mkdir()
    got = pointers.resolve(tmp_path, pointers.parse("pkg/*"))
    assert [p.name for p in got] == ["a.py"]


def test_resolve_confines_symlinks_to_root(tmp_path: Path) -> None:
    # A symlink inside the root pointing outside is rejected, directly and via a glob.
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    secret = _write(outside / "secret.py", "SECRET = 1\n")
    (tmp_path / "link.py").symlink_to(secret)
    with pytest.raises(DocsError, match="outside the project root"):
        pointers.resolve(tmp_path, pointers.parse("link.py"))
    (tmp_path / "pkg").mkdir()
    _write(tmp_path / "pkg" / "ok.py")
    (tmp_path / "pkg" / "evil.py").symlink_to(secret)
    with pytest.raises(DocsError, match="outside the project root"):
        pointers.resolve(tmp_path, pointers.parse("pkg/*.py"))


def test_resolve_symlink_inside_root_allowed(tmp_path: Path) -> None:
    target = _write(tmp_path / "real" / "a.py")
    (tmp_path / "alias.py").symlink_to(target)
    assert pointers.resolve(tmp_path, pointers.parse("alias.py")) == [tmp_path / "alias.py"]
    real = tmp_path / "real"
    link_root = tmp_path / "linkroot"
    link_root.symlink_to(real, target_is_directory=True)
    assert [p.name for p in pointers.resolve(link_root, pointers.parse("a.py"))] == ["a.py"]


# -- symbol_text --------------------------------------------------------------------------------
PY_SOURCE = '''import os

@decorator
def decorated(x: int) -> int:
    """Doc."""
    return x


def other() -> None:
    return None


class K:
    def method(self) -> str:
        return "m"
'''


def test_symbol_text_returns_exact_source_with_decorator(tmp_path: Path) -> None:
    path = _write(tmp_path / "mod.py", PY_SOURCE)
    text, exact = pointers.symbol_text(path, "decorated")
    assert exact is True
    assert text.startswith("@decorator\n")
    assert text.endswith("return x")
    assert "def other" not in text


def test_symbol_text_class_and_unknown_and_fallback(tmp_path: Path) -> None:
    path = _write(tmp_path / "mod.py", PY_SOURCE)
    text, exact = pointers.symbol_text(path, "K")
    assert exact is True
    assert text.startswith("class K:")
    assert "def method" in text
    with pytest.raises(DocsError, match="not defined"):
        pointers.symbol_text(path, "nope")
    notes = _write(tmp_path / "notes.txt", "line one\nline two\n")
    text, exact = pointers.symbol_text(notes, "whatever")
    assert (text, exact) == ("line one\nline two\n", False)


# -- code_hash ----------------------------------------------------------------------------------
def test_code_hash_tracks_symbol_not_neighbours(tmp_path: Path) -> None:
    path = tmp_path / "mod.py"
    _write(path, "def f():\n    return 1\n\ndef g():\n    return 2\n")
    before = pointers.code_hash(tmp_path, ["mod.py::f"])
    _write(path, "def f():\n    return 1\n\ndef g():\n    return 99\n")
    assert pointers.code_hash(tmp_path, ["mod.py::f"]) == before  # g changed, f did not
    _write(path, "def f():\n    return 9\n\ndef g():\n    return 99\n")
    assert pointers.code_hash(tmp_path, ["mod.py::f"]) != before  # f changed


def test_code_hash_stable_and_prefixed(tmp_path: Path) -> None:
    _write(tmp_path / "a.py")
    value = pointers.code_hash(tmp_path, ["a.py"])
    assert value == pointers.code_hash(tmp_path, ["a.py"])
    assert value.startswith("sha256:")


# -- files_of -----------------------------------------------------------------------------------
def test_files_of_dedups_sorts_and_handles_symbols(tmp_path: Path) -> None:
    _write(tmp_path / "pkg" / "b.py")
    _write(tmp_path / "pkg" / "a.py", "def f(): ...\n")
    got = pointers.files_of(tmp_path, ["pkg/*.py", "pkg/a.py", "pkg/b.py", "pkg/a.py::f"])
    assert got == ["pkg/a.py", "pkg/b.py"]
    _write(tmp_path / "pkg" / "sub" / "c.py")
    assert pointers.files_of(tmp_path, ["pkg/sub/c.py"]) == ["pkg/sub/c.py"]
