"""Write a generated project's unit docs from its store nodes (Phase 6: docs are canonical).

Every store write of a node's spec, contract, settings or dependencies goes through `write_node_docs`, so
`<project root>/specs/<node-path>/{functional,design,interface}.md` always reflects what the runner wrote.
Changes made outside the runner (an editor, git) flow back the other way: the spec planner re-ingests any
doc whose normalised hash differs from the hash recorded at the last write (`nai.docs.ingest.sync_project`).

Mapping (design section 2.1): the root node is the project unit; `application` nodes are application units;
every other kind is a component unit; integration nodes have no docs (they use their parent's). The node's
`spec_text` is the functional body verbatim; its contract is a `contract` machine block in interface.md.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import paths
from . import frontmatter, markdown
from .model import FORMAT_VERSION, DocsError

DOCS_DIR = "specs"
#: Approval stage -> the doc the owner reviewed.
STAGE_DOC = {"component-map": "interface", "interfaces": "interface", "component-spec": "functional"}


def _segment(value: str) -> str:
    seg = re.sub(r"[^a-z0-9_-]+", "-", str(value).lower()).strip("-_")
    return (seg or "unit")[:64]


def unit_id(project: dict[str, Any], node_path: str) -> str:
    """Stable frontmatter id: the project slug, then one segment per node-path part."""
    root = _segment(project.get("slug") or project.get("name") or "project")
    if not root[0].isalnum():
        root = "p" + root
    parts = [_segment(p) for p in str(node_path or "").split("/") if p]
    return ".".join([root, *parts])


def unit_dir(project_root: str | Path, node_path: str) -> Path:
    base = Path(project_root) / DOCS_DIR
    return base.joinpath(*[p for p in str(node_path or "").split("/") if p])


def level_for(node: dict[str, Any]) -> str:
    if not node.get("parent_id"):
        return "project"
    return "application" if node.get("kind") == "application" else "component"


def has_docs(node: dict[str, Any]) -> bool:
    return node.get("kind") != "integration"


def _existing(path: Path) -> tuple[dict[str, Any], str] | None:
    if not path.is_file():
        return None
    try:
        return frontmatter.parse(path.read_text(encoding="utf-8"), expected_doc=path.stem)
    except DocsError:
        return None


def _title(node: dict[str, Any]) -> str:
    return str(node.get("name") or "unit").replace("-", " ").strip().capitalize() or "Unit"


def _bodies(node: dict[str, Any]) -> dict[str, str]:
    title = _title(node)
    spec = str(node.get("spec_text") or "").strip()
    objective = str(node.get("objective") or "").strip()
    functional = spec if spec else f"# {title}\n\n{objective}".rstrip()
    contract = node.get("contract") or {}
    interface = f"# {title}: interface"
    if contract:
        interface += ("\n\n```nai-interface kind=\"contract\"\n"
                      + json.dumps(contract, indent=1, sort_keys=True, ensure_ascii=False) + "\n```")
    return {"functional": functional, "design": f"# {title}: design", "interface": interface}


def write_node_docs(project_root: str | Path, project: dict[str, Any], node: dict[str, Any], *,
                    parent_unit: str, uses: list[str]) -> dict[str, str]:
    """Write (or refresh) one node's unit docs. Returns ``{doc kind: normalised hash}`` of the docs on disk.

    Frontmatter the runner does not own (status, hashes) is preserved, and a file whose body is unchanged is
    not rewritten, so repeated writes are no-ops."""
    root = Path(project_root)
    directory = unit_dir(root, str(node.get("path") or ""))
    uid = unit_id(project, str(node.get("path") or ""))
    level = level_for(node)
    hashes: dict[str, str] = {}
    for kind, body in _bodies(node).items():
        path = directory / f"{kind}.md"
        old = _existing(path)
        meta: dict[str, Any] = dict(old[0]) if old else {"status": "unreviewed"}
        meta.update(format_version=FORMAT_VERSION, id=uid, parent=parent_unit, level=level, doc=kind)
        if kind == "functional":
            meta.setdefault("code_paths", [])
            meta["title"] = _title(node)
        if kind == "interface":
            meta["uses"] = sorted(uses)
            meta["interface_source"] = "contract"
        text = frontmatter.render(meta) + "\n" + body.strip() + "\n"
        if old is None or path.read_text(encoding="utf-8") != text:
            paths.write_atomic(path, text, root=root)
        hashes[kind] = markdown.normalized_hash("\n" + body.strip() + "\n")
    return hashes


def read_doc(project_root: str | Path, project: dict[str, Any], node: dict[str, Any], kind: str) -> tuple[str, str]:
    """``(body, normalised hash)`` of one of a node's docs as it is on disk ("", "" if absent)."""
    path = unit_dir(project_root, str(node.get("path") or "")) / f"{kind}.md"
    found = _existing(path)
    if found is None:
        return "", ""
    _meta, body = found
    return body, markdown.normalized_hash(body)


def contract_from_body(body: str) -> dict[str, Any] | None:
    """The JSON of an interface doc's contract block, or None when it has none (or it is invalid)."""
    for block in markdown.machine_blocks(body):
        if block.kind == "contract":
            try:
                data = json.loads(block.body or "{}")
            except ValueError:
                return None
            return data if isinstance(data, dict) else None
    return None
