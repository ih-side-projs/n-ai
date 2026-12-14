"""Load a docs root into a unit tree. Deterministic; nothing is imported or executed.

Problems are collected as findings rather than raised, so one bad doc does not hide the rest.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import frontmatter
from .model import (
    CONFIG_FILE,
    DEFAULT_ROOTS,
    DOC_TYPES,
    ID_RE,
    INDEX_FILE,
    REQUIRED_DOCS,
    Doc,
    DocsConfig,
    DocsError,
    Unit,
)

MAX_DOC_BYTES = 256 * 1024
MAX_UNITS = 5000


@dataclass(frozen=True)
class Finding:
    level: str          # error | warning | info
    where: str          # unit id or relative path
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"level": self.level, "where": self.where, "message": self.message}


@dataclass
class DocTree:
    repo_root: Path
    docs_root: Path
    config: DocsConfig
    units: dict[str, Unit] = field(default_factory=dict)
    root_id: str | None = None
    findings: list[Finding] = field(default_factory=list)

    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.repo_root.resolve()).as_posix()
        except ValueError:
            return str(path)

    def ancestors(self, unit_id: str) -> list[Unit]:
        """Root first, excluding the unit itself."""
        chain: list[Unit] = []
        seen: set[str] = set()
        current = self.units.get(unit_id)
        while current is not None and current.parent and current.parent not in seen:
            seen.add(current.parent)
            parent = self.units.get(current.parent)
            if parent is None:
                break
            chain.append(parent)
            current = parent
        return list(reversed(chain))

    def subtree(self, unit_id: str) -> set[str]:
        out: set[str] = set()
        stack = [unit_id]
        while stack:
            uid = stack.pop()
            if uid in out or uid not in self.units:
                continue
            out.add(uid)
            stack.extend(self.units[uid].children)
        return out

    def walk(self) -> list[Unit]:
        """Units in tree order (depth first, children sorted by id); orphans are not included."""
        order: list[Unit] = []
        if self.root_id is None:
            return order
        stack = [self.root_id]
        seen: set[str] = set()
        while stack:
            uid = stack.pop()
            if uid in seen:
                continue
            seen.add(uid)
            unit = self.units[uid]
            order.append(unit)
            stack.extend(sorted(unit.children, reverse=True))
        return order

    def depth(self, unit_id: str) -> int:
        return len(self.ancestors(unit_id))

    def callers(self, unit_id: str) -> list[str]:
        return sorted(u.id for u in self.units.values() if unit_id in u.uses)


def repo_root_for(start: Path) -> Path:
    """The git top-level containing *start*, or *start* itself."""
    try:
        out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, timeout=10, check=False)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip()).resolve()
    except (OSError, subprocess.SubprocessError):
        pass
    return start.resolve()


def find_docs_root(repo_root: Path, explicit: str | Path | None = None) -> Path | None:
    if explicit is not None:
        path = Path(explicit)
        return (path if path.is_absolute() else repo_root / path).resolve()
    for candidate in DEFAULT_ROOTS:
        path = repo_root / candidate
        if path.is_dir():
            return path.resolve()
    return None


def _walk(root: Path) -> list[Path]:
    """Every entry below *root*, sorted, never descending through a symlinked directory."""
    entries: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(dirpath)
        dirnames.sort()
        for name in dirnames:
            if (base / name).is_symlink():
                entries.append(base / name)     # reported by the caller, never entered
        dirnames[:] = [d for d in dirnames if not (base / d).is_symlink()]
        entries.extend(base / f for f in filenames)
    return sorted(entries)


def load(repo_root: Path, docs_root: Path) -> DocTree:
    """Load the docs tree from disk."""
    repo_root, docs_root = repo_root.resolve(), docs_root.resolve()
    findings: list[Finding] = []
    try:
        config = DocsConfig.load(docs_root)
    except DocsError as exc:
        findings.append(Finding("error", CONFIG_FILE, str(exc)))
        config = DocsConfig()
    tree = DocTree(repo_root, docs_root, config, findings=findings)
    if docs_root != repo_root and repo_root not in docs_root.parents:
        tree.findings.append(Finding("error", str(docs_root), "docs root is outside the repository"))
        return tree

    items: list[tuple[Path, str]] = []
    for path in _walk(docs_root):
        if path.is_symlink():
            tree.findings.append(Finding("error", tree.rel(path), "symlinks are not allowed in a docs tree"))
            continue
        if not path.is_file() or path.suffix != ".md" and path.name != CONFIG_FILE:
            continue
        if path.parent == docs_root and path.name in (INDEX_FILE, CONFIG_FILE):
            continue
        if path.name == CONFIG_FILE:
            tree.findings.append(Finding("warning", tree.rel(path), f"{CONFIG_FILE} is only read at the docs root"))
            continue
        if path.stat().st_size > MAX_DOC_BYTES:
            tree.findings.append(Finding("error", tree.rel(path), f"larger than {MAX_DOC_BYTES // 1024} KiB"))
            continue
        items.append((path, path.read_text(encoding="utf-8", errors="replace")))
    return _assemble(tree, docs_root, items)


def load_files(repo_root: Path, docs_root: Path, files: dict[str, str]) -> DocTree:
    """Load the docs tree from in-memory markdown, e.g. the files at a git revision.

    *files* maps paths relative to *repo_root* to their text; only files under *docs_root* are read.
    """
    repo_root, docs_root = repo_root.resolve(), docs_root.resolve()
    findings: list[Finding] = []
    try:
        config = DocsConfig.load(docs_root)
    except DocsError as exc:
        findings.append(Finding("error", CONFIG_FILE, str(exc)))
        config = DocsConfig()
    tree = DocTree(repo_root, docs_root, config, findings=findings)
    if docs_root != repo_root and repo_root not in docs_root.parents:
        tree.findings.append(Finding("error", str(docs_root), "docs root is outside the repository"))
        return tree
    items: list[tuple[Path, str]] = []
    for relative in sorted(files):
        path = (repo_root / relative).resolve()
        if docs_root not in path.parents or path.suffix != ".md":
            continue
        if path.parent == docs_root and path.name in (INDEX_FILE, CONFIG_FILE):
            continue
        text = files[relative]
        if len(text.encode("utf-8", "replace")) > MAX_DOC_BYTES:
            tree.findings.append(Finding("error", tree.rel(path), f"larger than {MAX_DOC_BYTES // 1024} KiB"))
            continue
        items.append((path, text))
    return _assemble(tree, docs_root, items)


def _assemble(tree: DocTree, docs_root: Path, items: list[tuple[Path, str]]) -> DocTree:
    """Build units from ``(path, text)`` doc files (both disk and in-memory loading share this)."""
    if len(items) > MAX_UNITS * len(DOC_TYPES):
        tree.findings.append(Finding("error", tree.rel(docs_root), f"more than {MAX_UNITS} units"))
        return tree
    dirs: dict[Path, Unit] = {}
    for path, raw in items:
        if len(dirs) > MAX_UNITS:
            tree.findings.append(Finding("error", tree.rel(docs_root), f"more than {MAX_UNITS} units"))
            break
        kind = path.stem
        if kind not in DOC_TYPES:
            tree.findings.append(Finding("warning", tree.rel(path), "not a unit doc (expected functional, design, "
                                                                    "interface or decisions); ignored"))
            continue
        try:
            meta, body = frontmatter.parse(raw, expected_doc=kind)
        except DocsError as exc:
            tree.findings.append(Finding("error", tree.rel(path), str(exc)))
            continue
        doc = Doc(path, kind, meta, body, raw)
        unit = dirs.get(path.parent)
        if unit is None:
            unit = Unit(meta["id"], meta["parent"], meta["level"], path.parent)
            dirs[path.parent] = unit
        for key in ("id", "parent", "level"):
            if meta[key] != getattr(unit, key):
                tree.findings.append(Finding("error", tree.rel(path),
                                             f"{key} = {meta[key]!r} differs from the unit's other docs "
                                             f"({getattr(unit, key)!r})"))
        unit.docs[kind] = doc

    by_dir: dict[Path, str] = {}
    for unit_dir, unit in sorted(dirs.items()):
        if not ID_RE.match(unit.id):
            tree.findings.append(Finding("error", tree.rel(unit_dir),
                                         f"invalid id {unit.id!r} (lowercase dotted segments: a-z, 0-9, '_', '-')"))
            continue
        if unit.id in tree.units:
            tree.findings.append(Finding("error", tree.rel(unit_dir),
                                         f"duplicate id {unit.id!r} (also {tree.rel(tree.units[unit.id].dir)})"))
            continue
        tree.units[unit.id] = unit
        by_dir[unit_dir] = unit.id
        missing = [d for d in REQUIRED_DOCS if d not in unit.docs]
        if missing:
            tree.findings.append(Finding("error", unit.id, f"missing docs: {', '.join(m + '.md' for m in missing)}"))

    roots = [u for u in tree.units.values() if not u.parent]
    if not tree.units:
        return tree
    if len(roots) != 1:
        tree.findings.append(Finding("error", tree.rel(docs_root),
                                     f"expected exactly one project unit (parent = \"\"), found {len(roots)}"))
    for root in roots:
        if root.level != "project":
            tree.findings.append(Finding("error", root.id, "the unit without a parent must have level = \"project\""))
        if root.dir != docs_root:
            tree.findings.append(Finding("error", root.id, "the project unit's docs must sit directly in the docs root"))
    if roots:
        tree.root_id = sorted(roots, key=lambda u: (u.dir != docs_root, u.id))[0].id

    for unit in tree.units.values():
        if not unit.parent:
            continue
        parent = tree.units.get(unit.parent)
        if parent is None:
            tree.findings.append(Finding("error", unit.id, f"parent {unit.parent!r} does not exist"))
            continue
        parent.children.append(unit.id)
        allowed = {"project": ("application",), "application": ("component",), "component": ("component",)}
        if unit.level not in allowed[parent.level]:
            tree.findings.append(Finding("error", unit.id,
                                         f"a {unit.level} cannot be a child of a {parent.level} "
                                         f"(allowed: {', '.join(allowed[parent.level])})"))
        if unit.dir.parent != parent.dir:
            tree.findings.append(Finding("error", unit.id,
                                         f"its directory must be a direct subdirectory of its parent's "
                                         f"({tree.rel(parent.dir)})"))
        if unit.level == "project":
            tree.findings.append(Finding("error", unit.id, "only the root unit may be a project"))
    for unit in tree.units.values():
        unit.children.sort()
    reachable = {u.id for u in tree.walk()}
    for uid in sorted(set(tree.units) - reachable):
        if tree.units[uid].parent:
            tree.findings.append(Finding("error", uid, "not reachable from the project unit (cycle or missing parent)"))
    return tree
