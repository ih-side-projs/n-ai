"""Write a generated project's unit docs from its store nodes (Phase 6: docs are canonical).

Every store write of a node's spec, contract, settings or dependencies goes through `write_node_docs`, so
`<project root>/specs/<node-path>/{functional,design,interface}.md` always reflects what the runner wrote.
Changes made outside the runner (an editor, git) flow back the other way: the spec planner re-ingests any
doc whose normalised hash differs from the hash recorded at the last write (`nai.docs.ingest.sync_project`).

Mapping (design section 2.1, as built in Phase 6b): the tree is always project -> application -> component.

- Multi-application project: the root node is the project unit; `application` nodes are application units.
- Single-application project (no `application` node): the root node's spec is the application's, so the
  root backs two units: the project unit (`specs/`, the project brief; hashes kept under ``project.*`` keys)
  and the application unit (`specs/app/`, the root's spec and contract; the root's ``doc_id``). Its
  components live under `specs/app/`.
- Every other kind is a component unit; integration nodes have no docs (they use their parent's).

A node's `spec_text` is its functional body verbatim; its contract is a `contract` block in interface.md.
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
#: Directory (and id segment) of a single-application project's application unit.
APP_SEGMENT = "app"
#: Prefix of the root node's doc-hash keys for the project unit in a single-application project.
PROJECT_PREFIX = "project."
DOC_KINDS = ("functional", "design", "interface")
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


def level_for(node: dict[str, Any], single_app: bool = False) -> str:
    """Level of the unit holding *node*'s own spec (a single-app root's spec is the application's)."""
    if not node.get("parent_id"):
        return "application" if single_app else "project"
    return "application" if node.get("kind") == "application" else "component"


def doc_path(node: dict[str, Any], single_app: bool) -> str:
    """Path (under `specs/`) of the unit holding *node*'s own spec."""
    path = str(node.get("path") or "")
    if not single_app:
        return path if node.get("parent_id") else ""
    if not node.get("parent_id"):
        return APP_SEGMENT
    return f"{APP_SEGMENT}/{path}"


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


def _write_unit(root: Path, directory: Path, bodies: dict[str, str], *, uid: str, parent_unit: str,
                level: str, title: str, uses: list[str] | None) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for kind, body in bodies.items():
        path = directory / f"{kind}.md"
        old = _existing(path)
        meta: dict[str, Any] = dict(old[0]) if old else {"status": "unreviewed"}
        meta.update(format_version=FORMAT_VERSION, id=uid, parent=parent_unit, level=level, doc=kind)
        if kind == "functional":
            meta.setdefault("code_paths", [])
            meta["title"] = title
        if kind == "interface":
            meta["uses"] = sorted(uses or [])
            meta["interface_source"] = "contract"
            # Nothing machine-checks an interface without a contract block yet: say so (design 3.4).
            has_block = "```nai-interface" in body
            if not has_block and meta.get("status") == "unreviewed":
                meta["status"] = "unverified"
            elif has_block and meta.get("status") == "unverified":
                meta["status"] = "unreviewed"
        text = frontmatter.render(meta) + "\n" + body.strip() + "\n"
        if old is None or path.read_text(encoding="utf-8") != text:
            paths.write_atomic(path, text, root=root)
        hashes[kind] = markdown.normalized_hash("\n" + body.strip() + "\n")
    return hashes


def _project_bodies(project: dict[str, Any], node: dict[str, Any]) -> dict[str, str]:
    title = str(project.get("name") or _title(node)).strip() or "Project"
    brief = str(project.get("brief") or "").strip() or str(node.get("objective") or "").strip()
    return {"functional": f"# {title}\n\n{brief}".rstrip(), "design": f"# {title}: design",
            "interface": f"# {title}: interface"}


def write_node_docs(project_root: str | Path, project: dict[str, Any], node: dict[str, Any], *,
                    parent_unit: str, uses: list[str], single_app: bool = False) -> dict[str, str]:
    """Write (or refresh) one node's unit docs. Returns ``{doc kind: normalised hash}`` of the docs on disk
    (for a single-app root, the project unit's hashes are included under ``project.<kind>`` keys).

    Frontmatter the runner does not own (status, hashes) is preserved, and a file whose body is unchanged is
    not rewritten, so repeated writes are no-ops."""
    root = Path(project_root)
    rel = doc_path(node, single_app)
    project_uid = unit_id(project, "")
    hashes: dict[str, str] = {}
    if single_app and not node.get("parent_id"):
        proj_title = str(project.get("name") or _title(node)).strip() or "Project"
        project_hashes = _write_unit(root, unit_dir(root, ""), _project_bodies(project, node), uid=project_uid,
                                     parent_unit="", level="project", title=proj_title, uses=[])
        hashes.update({PROJECT_PREFIX + k: v for k, v in project_hashes.items()})
        parent_unit = project_uid
    level = level_for(node, single_app)
    hashes.update(_write_unit(root, unit_dir(root, rel), _bodies(node), uid=unit_id(project, rel),
                              parent_unit=parent_unit if level != "project" else "", level=level,
                              title=_title(node), uses=uses))
    return hashes


def remove_synthetic_app(project_root: str | Path, project: dict[str, Any]) -> bool:
    """Delete a single-app project's application unit files once the project has real applications.

    Only files whose frontmatter id is the synthetic application id are removed; anything else is kept."""
    directory = unit_dir(project_root, APP_SEGMENT)
    uid = unit_id(project, APP_SEGMENT)
    removed = False
    for kind in (*DOC_KINDS, "decisions"):
        path = directory / f"{kind}.md"
        found = _existing(path)
        if found is not None and found[0].get("id") == uid and found[0].get("level") == "application":
            path.unlink()
            removed = True
    return removed


def read_doc(project_root: str | Path, project: dict[str, Any], node: dict[str, Any], kind: str, *,
             single_app: bool = False) -> tuple[str, str]:
    """``(body, normalised hash)`` of one of a node's own docs as it is on disk ("", "" if absent)."""
    path = unit_dir(project_root, doc_path(node, single_app)) / f"{kind}.md"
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
