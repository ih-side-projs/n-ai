"""``nai docs check``: structure, frontmatter, caps, links, pointers, interface blocks, uses vs imports,
requirement IDs, staleness and the generated index (design sections 3-7)."""
from __future__ import annotations

import ast
from pathlib import Path

from .. import paths
from . import extract, index, markdown, pointers
from .model import INDEX_FILE, TODO_MARKER, DocsError, Unit
from .tree import DocTree, Finding


def _err(where: str, msg: str) -> Finding:
    return Finding("error", where, msg)


def _warn(where: str, msg: str) -> Finding:
    return Finding("warning", where, msg)


def _info(where: str, msg: str) -> Finding:
    return Finding("info", where, msg)


#: Block kinds whose extractors only read files (ast / bytes); safe for repos N-AI does not trust.
READ_ONLY_KINDS = ("python-api", "json-schema")


def check(tree: DocTree, *, regenerate: bool = True, trusted_extractors: bool = True) -> list[Finding]:
    """Every finding for *tree*. ``regenerate=False`` skips interface-block extraction (faster).

    ``trusted_extractors=False`` (import/adopt of a foreign repo) regenerates only read-only block kinds;
    blocks whose extractors import code are reported as unverified instead of being run."""
    out = list(tree.findings)
    for unit in sorted(tree.units.values(), key=lambda u: u.id):
        out += _check_unit(tree, unit, regenerate=regenerate, trusted_extractors=trusted_extractors)
    out += _check_uses_imports(tree)
    out += _check_requirements(tree)
    out += _check_index(tree)
    return out


# ----------------------------------------------------------------------------- per unit
def _check_unit(tree: DocTree, unit: Unit, *, regenerate: bool, trusted_extractors: bool = True) -> list[Finding]:
    out: list[Finding] = []
    cfg = tree.config
    for kind, doc in sorted(unit.docs.items()):
        where = f"{unit.id}/{kind}.md"
        try:
            blocks = markdown.machine_blocks(doc.body)
        except DocsError as exc:
            out.append(_err(where, str(exc)))
            blocks = []
        tokens = markdown.prose_tokens(doc.body)
        cap = cfg.caps.get((unit.level, kind))
        if cap is not None and tokens > cap:
            out.append(_err(where, f"prose is {tokens} tokens; the cap for a {unit.level} {kind} doc is {cap}"))
        if TODO_MARKER in doc.body:
            out.append(_err(where, f"unfilled scaffold placeholder ({TODO_MARKER}) left in the doc"))
        if blocks and kind != "interface":
            out.append(_err(where, "nai-interface blocks belong in interface.md only"))
        if doc.status == "unverified" and kind != "interface":
            out.append(_err(where, "status = \"unverified\" applies to interface docs only"))
        if doc.status != "reviewed":
            out.append(_info(where, f"status = {doc.status!r}: not authoritative until reviewed"))
        for block in blocks:
            size = markdown.estimate_tokens(block.body)
            if size > cfg.machine_block_max:
                out.append(_err(where, f"{block.kind} block is {size} tokens (max {cfg.machine_block_max}): "
                                       "split this unit into sub-components"))
            elif size > cfg.machine_block_warn:
                out.append(_warn(where, f"{block.kind} block is {size} tokens (warn at {cfg.machine_block_warn}): "
                                        "consider splitting this unit"))
        out += _check_links(tree, unit, kind, doc.body, where)
        if kind == "interface":
            out += _check_interface(tree, unit, blocks, where, regenerate=regenerate,
                                    trusted_extractors=trusted_extractors)
    if unit.functional:
        where = f"{unit.id}/functional.md"
        summary = markdown.summary(unit.functional.body)
        if not summary:
            out.append(_err(where, "no summary sentence: the first prose paragraph feeds INDEX.md"))
        elif markdown.estimate_tokens(summary) > cfg.index_summary_max:
            out.append(_err(where, f"summary sentence is {markdown.estimate_tokens(summary)} tokens "
                                   f"(max {cfg.index_summary_max} for INDEX.md)"))
        out += _check_pointers(tree, unit, where)
        language = unit.overrides.get("language")
        if language:
            from ..langs import support

            if not support.is_supported(language):
                out.append(_warn(where, f"language {language!r} is not supported: navigation only "
                                        "(docs, index, packs), no builds or writes"))
    out += _check_staleness(tree, unit)
    for used in unit.uses:
        if used == unit.id:
            out.append(_err(f"{unit.id}/interface.md", "a unit cannot use itself"))
        elif used not in tree.units:
            out.append(_err(f"{unit.id}/interface.md", f"uses unknown unit {used!r}"))
    return out


def _check_links(tree: DocTree, unit: Unit, kind: str, body: str, where: str) -> list[Finding]:
    out: list[Finding] = []
    base = unit.docs[kind].path.parent
    for target in markdown.links(body):
        candidate = (base / target)
        try:
            resolved = paths.resolve_within(tree.repo_root, candidate)
        except paths.LayoutError:
            out.append(_err(where, f"link {target!r} points outside the repository"))
            continue
        if not resolved.exists():
            out.append(_err(where, f"broken link {target!r}"))
    return out


def _check_pointers(tree: DocTree, unit: Unit, where: str) -> list[Finding]:
    out: list[Finding] = []
    for key, values in (("code_paths", unit.code_paths), ("test_paths", unit.test_paths)):
        for raw in values:
            try:
                ptr = pointers.parse(raw)
                files = pointers.resolve(tree.repo_root, ptr)
                if not files:
                    out.append(_err(where, f"{key}: {raw!r} matches no files"))
                    continue
                if ptr.symbol:
                    _text, exact = pointers.symbol_text(files[0], ptr.symbol)
                    if not exact:
                        out.append(_info(where, f"{key}: {raw!r}: no symbol support for this language; "
                                                "the whole file is used"))
            except DocsError as exc:
                out.append(_err(where, f"{key}: {exc}"))
    return out


def _check_interface(tree: DocTree, unit: Unit, blocks: list[markdown.MachineBlock], where: str, *,
                     regenerate: bool, trusted_extractors: bool = True) -> list[Finding]:
    out: list[Finding] = []
    doc = unit.interface
    assert doc is not None
    if not blocks:
        if doc.status != "unverified":
            out.append(_warn(where, "no nai-interface block: nothing machine-checks this interface "
                                    "(mark status = \"unverified\" if none can be generated)"))
        return out
    if doc.status == "unverified":
        return out
    for block in blocks:
        if block.kind == "contract":
            try:
                extract.contract(block, unit, tree.repo_root)
            except DocsError as exc:
                out.append(_err(where, str(exc)))
            continue
        if not regenerate:
            continue
        if not trusted_extractors and block.kind not in READ_ONLY_KINDS:
            out.append(_info(where, f"{block.kind} block not verified: its extractor imports code, which is only "
                                    "done for N-AI's own docs"))
            continue
        try:
            expected = extract.generate(block, unit, tree.repo_root)
        except DocsError as exc:
            out.append(_err(where, f"{block.kind} block cannot be generated: {exc}"))
            continue
        except Exception as exc:  # noqa: BLE001 - an extractor bug must be reported, not crash the check
            out.append(_err(where, f"{block.kind} block extractor failed: {type(exc).__name__}: {exc}"))
            continue
        if expected.rstrip("\n") != block.body.rstrip("\n"):
            out.append(_err(where, f"{block.kind} block{' ' + block.target if block.target else ''} does not "
                                   "match the code: run `nai docs sync`"))
    return out


def _check_staleness(tree: DocTree, unit: Unit) -> list[Finding]:
    out: list[Finding] = []
    try:
        code = pointers.code_hash(tree.repo_root, unit.code_paths) if unit.code_paths else ""
    except DocsError:
        code = None                                        # reported by the pointer check
    for kind, doc in sorted(unit.docs.items()):
        where = f"{unit.id}/{kind}.md"
        recorded = doc.hashes
        if not recorded:
            out.append(_info(where, "never acknowledged: run `nai docs ack` once it is accurate"))
            continue
        if recorded.get("doc") and recorded["doc"] != markdown.normalized_hash(doc.body):
            out.append(_warn(where, "doc changed since the last ack: the code may need updating "
                                    "(then run `nai docs ack`)"))
        if code is not None and recorded.get("code", "") != code:
            out.append(_warn(where, "code changed since the last ack: this doc may be stale "
                                    "(check it, then run `nai docs ack`)"))
    return out


# ----------------------------------------------------------------------------- uses vs imports
def _module_candidates(root: Path, module: str) -> list[str]:
    base = module.replace(".", "/")
    return [p for p in (f"{base}.py", f"{base}/__init__.py") if (root / p).is_file()]


def _imported_modules(source: str, rel: str, root: Path | None = None) -> set[str]:
    """Modules a file depends on. ``from pkg import name`` means ``pkg.name`` when that is a module file,
    and ``pkg`` itself otherwise (so ``from nai import layout`` depends on nai.layout, not on nai/__init__)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    package = rel[:-3].replace("/", ".")
    package = package.rsplit(".", 1)[0] if not rel.endswith("/__init__.py") else package[: -len(".__init__")]
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".") if package else []
                parts = parts[: len(parts) - (node.level - 1)] if node.level > 1 else parts
                mod = ".".join(parts + ([node.module] if node.module else []))
            else:
                mod = node.module or ""
            if not mod:
                continue
            attrs = False
            for a in node.names:
                sub = f"{mod}.{a.name}"
                if root is not None and _module_candidates(root, sub):
                    found.add(sub)
                elif root is None:
                    found.add(sub)
                    attrs = True
                else:
                    attrs = True
            if attrs or root is None:
                found.add(mod)
    return found


def import_edges(source: str, rel: str, root: Path) -> dict[str, set[str] | None]:
    """File-level import edges of one Python file: ``{imported file: names}``.

    ``names`` is None when the whole module is imported (``import x``, or ``from pkg import module``), else the
    set of names taken from it (``from x import a, b``). Only files under *root* are returned."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {}
    package = rel[:-3].replace("/", ".")
    package = package.rsplit(".", 1)[0] if not rel.endswith("/__init__.py") else package[: -len(".__init__")]
    edges: dict[str, set[str] | None] = {}

    def add(module: str, name: str | None) -> None:
        for cand in _module_candidates(root, module):
            current = edges.get(cand, set())
            if name is None or current is None:
                edges[cand] = None
            else:
                current.add(name)
                edges[cand] = current

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name, None)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".") if package else []
                parts = parts[: len(parts) - (node.level - 1)] if node.level > 1 else parts
                mod = ".".join(parts + ([node.module] if node.module else []))
            else:
                mod = node.module or ""
            if not mod:
                continue
            for alias in node.names:
                sub = f"{mod}.{alias.name}"
                if _module_candidates(root, sub):
                    add(sub, None)
                else:
                    add(mod, alias.name)
    return edges


def _check_uses_imports(tree: DocTree) -> list[Finding]:
    """For Python units: every import of a file another unit owns must be declared in ``uses``."""
    owners: dict[str, set[str]] = {}
    files_by_unit: dict[str, list[str]] = {}
    for unit in tree.units.values():
        try:
            files = pointers.files_of(tree.repo_root, unit.code_paths)
        except DocsError:
            continue
        files_by_unit[unit.id] = files
        for rel in files:
            owners.setdefault(rel, set()).add(unit.id)
    out: list[Finding] = []
    root = tree.repo_root
    for unit_id, files in sorted(files_by_unit.items()):
        unit = tree.units[unit_id]
        allowed = {unit_id} | {a.id for a in tree.ancestors(unit_id)} | tree.subtree(unit_id)
        for used in unit.uses:
            allowed |= tree.subtree(used)
        missing: dict[str, str] = {}
        for rel in files:
            if not rel.endswith(".py"):
                continue
            for module in sorted(_imported_modules((root / rel).read_text(encoding="utf-8", errors="replace"), rel,
                                                   root)):
                for candidate in _module_candidates(root, module):
                    unit_owners = owners.get(candidate, set())
                    if unit_owners and not unit_owners & allowed:
                        owner = sorted(unit_owners)[0]
                        missing.setdefault(owner, f"{rel} imports {module}")
        for owner, example in sorted(missing.items()):
            out.append(_err(f"{unit_id}/interface.md", f"uses does not list {owner!r} ({example})"))
    return out


# ----------------------------------------------------------------------------- requirements
def defined_requirements(tree: DocTree) -> dict[str, list[str]]:
    """Requirement or decision id -> units defining it (more than one is an error).

    Requirements come from ``functional.md``'s ``## Requirements`` section; decisions (for example closed
    design decisions such as ``D9``) from ``- **ID** ...`` items in ``decisions.md``."""
    defined: dict[str, list[str]] = {}
    for unit in tree.walk():
        if unit.functional:
            for rid, _text in markdown.requirements(unit.functional.body):
                defined.setdefault(rid, []).append(unit.id)
        decisions = unit.docs.get("decisions")
        if decisions:
            for rid, _text in markdown.decision_ids(decisions.body):
                defined.setdefault(rid, []).append(unit.id)
    return defined


def _check_requirements(tree: DocTree) -> list[Finding]:
    out: list[Finding] = []
    defined = defined_requirements(tree)
    for rid, units in sorted(defined.items()):
        if len(units) > 1:
            out.append(_err(units[1], f"requirement {rid} is also defined in {units[0]} (define it once)"))
    pattern = tree.config.requirement_regex()
    if pattern is None:
        return out
    referenced: dict[str, str] = {}
    for rel_dir in tree.config.requirement_references:
        try:
            base = paths.resolve_relative(tree.repo_root, rel_dir)
        except (paths.LayoutError, ValueError):
            out.append(_err("nai-docs.toml", f"requirements.references: {rel_dir!r} is not inside the repository"))
            continue
        for path in sorted(base.rglob("*.py")):
            if path.is_symlink() or "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in pattern.finditer(text):
                referenced.setdefault(match.group(0), tree.rel(path))
    for rid, where in sorted(referenced.items()):
        if rid not in defined:
            out.append(_err(where, f"references requirement {rid}, which no unit doc defines"))
    return out


# ----------------------------------------------------------------------------- index
def _check_index(tree: DocTree) -> list[Finding]:
    if not tree.units or tree.root_id is None:
        return []
    path = tree.docs_root / INDEX_FILE
    expected = index.render(tree)
    if not path.is_file():
        return [_err(tree.rel(path), "missing: run `nai docs index`")]
    if path.read_text(encoding="utf-8") != expected:
        return [_err(tree.rel(path), "out of date: run `nai docs index` (it is generated, never hand-edited)")]
    return []


def summarize(findings: list[Finding]) -> dict[str, int]:
    counts = {"error": 0, "warning": 0, "info": 0}
    for f in findings:
        counts[f.level] = counts.get(f.level, 0) + 1
    return counts

