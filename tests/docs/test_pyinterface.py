"""Public-interface and symbol extraction for Python (design sections 3.3-3.4, Finding 6)."""
from __future__ import annotations

import pytest

from nai.langs import pyinterface

SOURCE = '''import os

X = 1


def _private() -> None:
    ...


@decorator(arg=1)
def public(a, b: int = 2) -> str:
    """First line.

    More detail.
    """
    return ""


async def fetch(url: str) -> bytes:
    """Fetch a URL."""
    ...


class Widget:
    """A widget."""

    size: int
    _hidden: int = 3
    name = "w"

    def __init__(self, n: int) -> None:
        ...

    def _internal(self) -> None:
        ...

    def render(self) -> str:
        """Render it."""
        ...


class Outer:
    class Inner:
        """Nested class."""

        def make(self) -> "Outer.Inner":
            """Build one."""
            ...
'''


# -- public_interface: module ----------------------------------------------------------------
def test_public_interface_module_filters_and_formats() -> None:
    out = pyinterface.public_interface(SOURCE)
    # Only public names; private helpers are omitted.
    assert "def public(" in out and "async def fetch(" in out
    assert "class Widget:" in out and "class Outer:" in out
    assert "def _private" not in out and "def _internal" not in out
    # Decorators, first docstring line only, bodyless signature lines.
    assert "@decorator(arg=1)" in out
    assert "# First line." in out and "More detail" not in out
    assert "def public(a, b: int=2) -> str: ..." in out
    assert "async def fetch(url: str) -> bytes: ..." in out
    assert "# Fetch a URL." in out
    assert "def __init__(self, n: int) -> None: ..." in out
    assert "size: int" in out and "_hidden" not in out


def test_public_interface_nested_public_class() -> None:
    out = pyinterface.public_interface(SOURCE)
    assert "class Inner:" in out
    assert "def make(self) -> 'Outer.Inner': ..." in out


def test_public_interface_empty_class_and_no_defs() -> None:
    assert pyinterface.public_interface("class E:\n    _x: int\n") == "class E:\n    ..."
    assert pyinterface.public_interface("X = 1\n_y = 2\n") == ""
    assert pyinterface.public_interface("def a(): ...\ndef b(): ...\n") == "def a(): ...\n\ndef b(): ..."


# -- public_interface: symbol ----------------------------------------------------------------
def test_public_interface_symbol_class() -> None:
    out = pyinterface.public_interface(SOURCE, "Widget")
    assert out.startswith("class Widget:")
    assert "def render(self) -> str: ..." in out
    assert "def __init__" in out
    assert "def _internal" not in out


def test_public_interface_symbol_method_and_unknown() -> None:
    assert pyinterface.public_interface(SOURCE, "Widget.render") == "def render(self) -> str: ...\n    # Render it."
    assert pyinterface.public_interface(SOURCE, "NoSuchThing") == ""
    assert pyinterface.public_interface("def (") == ""


# -- symbol_source ---------------------------------------------------------------------------
def test_symbol_source_exact_with_decorator() -> None:
    text = pyinterface.symbol_source(SOURCE, "public")
    assert text is not None
    assert text.startswith("@decorator(arg=1)\ndef public(")
    assert text.rstrip().endswith('return ""')
    assert "async def fetch" not in text


def test_symbol_source_class_keeps_private_members() -> None:
    text = pyinterface.symbol_source(SOURCE, "Widget")
    assert text is not None
    assert text.startswith("class Widget:")
    assert "def _internal" in text  # exact source keeps private members


def test_symbol_source_nested_method() -> None:
    text = pyinterface.symbol_source(SOURCE, "Outer.Inner.make")
    assert text is not None
    assert text.lstrip().startswith("def make(")
    assert text.rstrip().endswith("...")


def test_symbol_source_missing_and_syntax_error_return_none() -> None:
    assert pyinterface.symbol_source(SOURCE, "Missing") is None
    assert pyinterface.symbol_source(SOURCE, "Widget.missing") is None
    assert pyinterface.symbol_source("class :", "X") is None


# -- defined_symbols -------------------------------------------------------------------------
def test_defined_symbols_order_and_nesting() -> None:
    src = "def a(): ...\nclass K:\n    def m(self): ...\n    class I:\n        def n(self): ...\n"
    assert pyinterface.defined_symbols(src) == ["a", "K", "K.m", "K.I", "K.I.n"]


def test_defined_symbols_includes_private() -> None:
    assert pyinterface.defined_symbols("def _p(): ...\n") == ["_p"]


def test_defined_symbols_syntax_error_empty() -> None:
    assert pyinterface.defined_symbols("def (") == []


# -- adapter hooks ---------------------------------------------------------------------------
def test_python_adapter_hooks_delegate() -> None:
    from nai.langs.python import PythonAdapter

    adapter = PythonAdapter()
    assert adapter.public_interface("def f(): ...\n") == "def f(): ..."
    assert adapter.symbol_source("def f(): ...\n", "f") == "def f(): ..."


@pytest.mark.parametrize("src", ["", "x = 1", "import os"])
def test_public_interface_no_defs_is_empty(src: str) -> None:
    assert pyinterface.public_interface(src) == ""


def test_facade_module_lists_its_reexports():
    from nai.langs.pyinterface import public_interface

    facade = "from .store import Store, _private\nfrom .errors import StoreError as StoreError\n"
    assert public_interface(facade) == "# re-exports: Store, StoreError"
    with_all = "from .a import X, Y\n__all__ = ['X', 'Z', '_hidden']\n\n\ndef Z():\n    pass\n"
    assert public_interface(with_all).splitlines()[-1] == "# re-exports: X"
