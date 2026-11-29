"""Code pointers (``path``, ``glob/**``, ``path::Symbol``): parsing, confinement, symbol lookup, code hashes.

Pointers come from docs, which may come from an untrusted repo (section 9.4): they are relative only,
contain no ``..``, and must not resolve (through a symlink) outside the project root.
"""
from __future__ import annotations

import glob as _glob
import hashlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .. import paths
from .model import DocsError

_GLOB_CHARS = set("*?[")


@dataclass(frozen=True)
class Pointer:
    raw: str
    path: str               # relative POSIX path or glob
    symbol: str | None      # dotted symbol, or None for whole files

    @property
    def is_glob(self) -> bool:
        return any(c in _GLOB_CHARS for c in self.path)


def parse(raw: str) -> Pointer:
    text = str(raw).strip()
    path, sep, symbol = text.partition("::")
    if not path:
        raise DocsError(f"empty code pointer: {raw!r}")
    if "\\" in path or path.startswith("/") or (len(path) > 1 and path[1] == ":"):
        raise DocsError(f"code pointer must be a relative POSIX path: {raw!r}")
    parts = PurePosixPath(path).parts
    if any(p in ("..", "") for p in parts):
        raise DocsError(f"code pointer must not contain '..': {raw!r}")
    if sep:
        if not symbol or not all(s.isidentifier() for s in symbol.split(".")):
            raise DocsError(f"invalid symbol in code pointer: {raw!r}")
        if any(c in _GLOB_CHARS for c in path):
            raise DocsError(f"a symbol pointer cannot use a glob: {raw!r}")
    return Pointer(text, path, symbol or None)


def resolve(root: Path, pointer: Pointer) -> list[Path]:
    """Files a pointer names, sorted; every one confined to *root* (symlinks resolved)."""
    root = root.resolve()
    if pointer.is_glob:
        matches = sorted(_glob.glob(pointer.path, root_dir=root, recursive=True))
        files: list[Path] = []
        for rel in matches:
            candidate = root / rel
            try:
                resolved = paths.resolve_within(root, candidate)
            except paths.LayoutError:
                raise DocsError(f"{pointer.raw}: {rel} resolves outside the project root") from None
            if resolved.is_file():
                files.append(candidate)
        return files
    candidate = root / pointer.path
    try:
        resolved = paths.resolve_within(root, candidate)
    except paths.LayoutError:
        raise DocsError(f"{pointer.raw}: resolves outside the project root") from None
    if not resolved.is_file():
        raise DocsError(f"{pointer.raw}: no such file")
    return [candidate]


def adapter_for(path: Path):
    """The language adapter that owns *path*'s extension, or None."""
    from ..langs import registry

    for adapter in registry.all_adapters().values():
        if path.suffix and path.suffix in tuple(adapter.extensions):
            return adapter
    return None


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def symbol_text(path: Path, symbol: str) -> tuple[str, bool]:
    """(source, exact). Falls back to the whole file when the adapter has no ``symbol_source`` hook."""
    source = read_text(path)
    adapter = adapter_for(path)
    hook = getattr(adapter, "symbol_source", None) if adapter is not None else None
    if hook is None:
        return source, False
    found = hook(source, symbol)
    if found is None:
        raise DocsError(f"{path.name}: symbol {symbol!r} is not defined")
    return found, True


def pointer_text(root: Path, pointer: Pointer) -> list[tuple[str, str, bool]]:
    """``(label, text, exact)`` for each file (or the symbol) a pointer names."""
    out: list[tuple[str, str, bool]] = []
    base = root.resolve()
    for path in resolve(root, pointer):
        rel = path.relative_to(base).as_posix()     # resolve() returns base / <relative path>
        if pointer.symbol:
            text, exact = symbol_text(path, pointer.symbol)
            out.append((f"{rel}::{pointer.symbol}", text, exact))
        else:
            out.append((rel, read_text(path), True))
    return out


def code_hash(root: Path, raw_pointers: list[str]) -> str:
    """sha256 over the content each pointer names (sorted, labelled), for code -> docs staleness."""
    digest = hashlib.sha256()
    entries: list[tuple[str, str]] = []
    for raw in raw_pointers:
        for label, text, _exact in pointer_text(root, parse(raw)):
            entries.append((label, text))
    for label, text in sorted(entries):
        digest.update(label.encode("utf-8") + b"\0" + text.encode("utf-8") + b"\0")
    return "sha256:" + digest.hexdigest()


def files_of(root: Path, raw_pointers: list[str]) -> list[str]:
    """Relative POSIX paths of every file the pointers name (deduplicated, sorted)."""
    found: set[str] = set()
    for raw in raw_pointers:
        for path in resolve(root, parse(raw)):
            found.add(path.relative_to(root.resolve()).as_posix())
    return sorted(found)
