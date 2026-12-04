"""Write operations on unit docs: ``sync`` (regenerate machine blocks), ``ack`` (record hashes) and
``scaffold`` (create a unit). Every write is atomic and confined to the repository root."""
from __future__ import annotations

from importlib import resources
from pathlib import Path

from .. import paths
from . import extract, frontmatter, markdown, pointers
from .model import FORMAT_VERSION, ID_RE, LEVELS, REQUIRED_DOCS, DocsError, Unit
from .tree import DocTree


def _prefix(raw: str, body: str) -> str:
    """The frontmatter part of a file exactly as written (so sync never rewrites it)."""
    if not raw.endswith(body):
        raise DocsError("cannot locate the doc body")
    return raw[: len(raw) - len(body)]


def sync_unit(tree: DocTree, unit: Unit) -> bool:
    """Regenerate the generated blocks of one unit's interface.md. Returns True if the file changed."""
    doc = unit.interface
    if doc is None or doc.status == "unverified":
        return False
    blocks = markdown.machine_blocks(doc.body)
    body = doc.body
    for block in reversed(blocks):                       # back to front keeps earlier offsets valid
        if block.kind not in extract.GENERATED_KINDS:
            continue
        content = extract.generate(block, unit, tree.repo_root)
        body = markdown.replace_block_body(body, block, content)
    if body == doc.body:
        return False
    new_raw = _prefix(doc.raw, doc.body) + body
    paths.write_atomic(doc.path, new_raw, root=tree.repo_root)
    doc.raw, doc.body = new_raw, body
    return True


def ack_unit(tree: DocTree, unit: Unit) -> list[Path]:
    """Record each doc's normalised hash and the code hash, after checking the interface is in sync."""
    doc = unit.interface
    if doc is not None and doc.status != "unverified":
        for block in markdown.machine_blocks(doc.body):
            if block.kind in extract.GENERATED_KINDS:
                expected = extract.generate(block, unit, tree.repo_root)
                if expected.rstrip("\n") != block.body.rstrip("\n"):
                    raise DocsError(f"{unit.id}: interface blocks do not match the code; run `nai docs sync` first")
    code = pointers.code_hash(tree.repo_root, unit.code_paths) if unit.code_paths else ""
    written: list[Path] = []
    for _kind, d in sorted(unit.docs.items()):
        meta = dict(d.meta)
        meta["hashes"] = {"doc": markdown.normalized_hash(d.body), "code": code}
        if meta == d.meta:
            continue
        new_raw = frontmatter.render(meta) + d.body
        paths.write_atomic(d.path, new_raw, root=tree.repo_root)
        d.meta, d.raw = meta, new_raw
        written.append(d.path)
    return written


def _template(name: str) -> str:
    return resources.files("nai.docs").joinpath("templates").joinpath(f"{name}.md").read_text(encoding="utf-8")


def scaffold(repo_root: Path, docs_root: Path, unit_id: str, *, level: str, title: str, parent: str = "",
             parent_dir: Path | None = None, code_paths: list[str] | None = None,
             test_paths: list[str] | None = None, language: str | None = None) -> Path:
    """Create a unit directory with unreviewed skeleton docs. Fails if the unit already exists."""
    if not ID_RE.match(unit_id):
        raise DocsError(f"invalid id {unit_id!r}")
    if level not in LEVELS:
        raise DocsError(f"level must be one of {', '.join(LEVELS)}")
    if (level == "project") != (not parent):
        raise DocsError("a project has no parent; every other level needs --parent")
    for raw in [*(code_paths or []), *(test_paths or [])]:
        pointers.parse(raw)
    if not title.strip() or "\n" in title:
        raise DocsError("title must be one non-empty line")
    if level == "project":
        target = docs_root
    else:
        if parent_dir is None:
            raise DocsError(f"parent {parent!r} not found")
        target = parent_dir / unit_id.rsplit(".", 1)[-1]
    if any((target / f"{d}.md").exists() for d in REQUIRED_DOCS):
        raise DocsError(f"{target} already holds unit docs")
    paths.resolve_within(docs_root, target)          # stays inside the docs root (and so the repo)
    target.mkdir(parents=True, exist_ok=True)
    has_python = any(p.split("::", 1)[0].endswith(".py") for p in code_paths or [])
    blocks = '\n```nai-interface kind="python-api"\n```\n' if has_python else ""
    base = {"format_version": FORMAT_VERSION, "id": unit_id, "parent": parent, "level": level, "status": "unreviewed"}
    for kind in REQUIRED_DOCS:
        meta = dict(base, doc=kind)
        if kind == "functional":
            meta.update(title=title, code_paths=list(code_paths or []), test_paths=list(test_paths or []))
            if language:
                meta["overrides"] = {"language": language}
        if kind == "interface":
            meta.update(uses=[], interface_source="code")
        body = "\n" + _template(kind).replace("{title}", title).replace("{blocks}", blocks)
        paths.write_atomic(target / f"{kind}.md", frontmatter.render(meta) + body, root=repo_root)
    return target
