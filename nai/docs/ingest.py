"""``nai project import``: deterministic ingest of a repository that already has unit docs.

Design: docs/design/unit-docs.md section 8.2. No model is involved. The repository is treated as untrusted
and is never written to: N-AI keeps its own project directory under the output root and records the
source path, commit and import branch in the project settings.

Order of operations (nothing touches the store until every check has passed):

1. preflight: a local directory (no URLs); for a git repo, refuse dangerous repository config and a dirty
   working tree;
2. walk and validate the docs tree (`nai.docs.check` with read-only extractors only);
3. build or update the node tree: nodes are matched by frontmatter id (``nodes.doc_id``), unchanged units
   are left alone, changed ones are updated and staled through the store's own hash/stale rules;
4. record a validation/import report artifact and a ``project.imported`` event; create the import branch.

Importing the same repository twice changes nothing.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import layout, paths
from . import check, gitsafe, markdown, tree
from .model import DocsError, Unit
from .tree import DocTree, Finding

LEVEL_KIND = {"project": "project", "application": "application", "component": "component"}
STALE_FROM = ("approved", "ready", "running", "verifying", "done", "failed", "blocked", "escalated", "awaiting_approval")
#: Stray markdown that suggests docs exist in another format (reported as a proposal, never ingested).
CANDIDATE_DOCS = ("README.md", "SPEC.md", "DESIGN.md", "ARCHITECTURE.md", "docs/*.md", "doc/*.md")


@dataclass
class ImportReport:
    source: str
    docs_root: str = ""
    project_id: str = ""
    refused: str = ""
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    orphaned: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    proposal: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    commit: str = ""
    branch: str = ""
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        return not self.refused and not any(f.level == "error" for f in self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {"source": self.source, "docs_root": self.docs_root, "project_id": self.project_id,
                "ok": self.ok, "refused": self.refused, "created": self.created, "updated": self.updated,
                "unchanged": self.unchanged, "orphaned": self.orphaned, "proposal": self.proposal,
                "notes": self.notes, "commit": self.commit, "branch": self.branch, "dry_run": self.dry_run,
                "findings": [f.to_dict() for f in self.findings]}

    def summary(self) -> str:
        if self.refused:
            return f"refused: {self.refused}"
        errors = [f for f in self.findings if f.level == "error"]
        lines = [f"source: {self.source} (docs: {self.docs_root or '-'})"]
        if errors:
            lines.append(f"not imported: {len(errors)} validation errors")
            lines += [f"  ERROR {f.where}: {f.message}" for f in errors[:20]]
            if len(errors) > 20:
                lines.append(f"  ... and {len(errors) - 20} more (see --json)")
            return "\n".join(lines)
        verb = "would import" if self.dry_run else "imported"
        lines.append(f"{verb} into project {self.project_id or '(new)'}: {len(self.created)} created, "
                     f"{len(self.updated)} updated, {len(self.unchanged)} unchanged, {len(self.orphaned)} orphaned")
        if self.branch:
            lines.append(f"import branch: {self.branch} at {self.commit[:12]}")
        lines += [f"  note: {n}" for n in self.notes]
        if self.orphaned:
            lines.append("  orphaned (in the store, no longer in the docs; left untouched): " + ", ".join(self.orphaned))
        return "\n".join(lines)


def _refuse(report: ImportReport, why: str) -> ImportReport:
    report.refused = why
    return report


def _candidates(repo: Path, docs_root: Path | None, t: DocTree | None) -> list[str]:
    """Non-conforming docs worth mapping into the format (reported as a pending proposal)."""
    found: set[str] = set()
    for pattern in CANDIDATE_DOCS:
        for path in sorted(repo.glob(pattern)):
            if path.is_file() and not path.is_symlink() and (docs_root is None or docs_root not in path.parents):
                found.add(path.relative_to(repo).as_posix())
    if t is not None:
        for f in t.findings:
            if f.level == "warning" and "not a unit doc" in f.message:
                found.add(f.where)
    return sorted(found)[:50]


def spec_text_for_unit(unit: Unit) -> str:
    """The node's ``spec_text`` for *unit*: its functional and design bodies."""
    parts = []
    for kind in ("functional", "design"):
        doc = unit.docs.get(kind)
        if doc is not None:
            parts.append(doc.body.strip())
    return "\n\n".join(parts) + "\n"


def contract_for_unit(unit: Unit) -> dict[str, Any]:
    """Interface facts the store hashes for dependents (STO-5): a change here stales the unit's dependents."""
    contract: dict[str, Any] = {}
    doc = unit.interface
    blocks: list[dict[str, str]] = []
    if doc is not None:
        for block in markdown.machine_blocks(doc.body):
            blocks.append({"kind": block.kind, "target": block.target})
            if block.kind == "contract":
                data = json.loads(block.body or "{}")
                if isinstance(data, dict):
                    contract.update(data)
    contract["unit_docs"] = {
        "interface_hash": markdown.normalized_hash(doc.body) if doc is not None else "",
        "interface_source": str((doc.meta if doc else {}).get("interface_source", "code")),
        "uses": sorted(unit.uses),
        "blocks": blocks,
    }
    return contract


def _settings(unit: Unit) -> dict[str, Any]:
    settings: dict[str, Any] = dict(unit.overrides)          # language / platform / package_name
    settings["unit_docs"] = {
        "id": unit.id, "level": unit.level, "title": unit.title,
        "status": {kind: d.status for kind, d in sorted(unit.docs.items())},
        "code_paths": unit.code_paths, "test_paths": unit.test_paths, "uses": sorted(unit.uses),
    }
    return settings


def _node_name(unit: Unit, taken: set[str]) -> str:
    base = layout.slugify(unit.id.rsplit(".", 1)[-1]) or "unit"
    name, n = base, 2
    while name in taken:
        name, n = f"{base}-{n}", n + 1
    taken.add(name)
    return name


def _find_project(store: Any, source: str) -> dict[str, Any] | None:
    for project in store.list_projects():
        if ((project.get("settings") or {}).get("import") or {}).get("source") == source:
            return project
    return None


def import_repo(store: Any, path: str | Path, *, docs_root: str | None = None, name: str | None = None,
                output_root: str | Path | None = None, dry_run: bool = False,
                today: str | None = None) -> ImportReport:
    """Validate and ingest a repository's unit docs into *store* (see the module docstring)."""
    text = str(path)
    report = ImportReport(source=text, dry_run=dry_run)
    if "://" in text or re.match(r"^[\w.-]+@[\w.-]+:", text):
        return _refuse(report, "only local paths can be imported (no URLs, no remote specs)")
    repo = Path(text).expanduser()
    if not repo.is_dir():
        return _refuse(report, f"not a directory: {repo}")
    repo = repo.resolve()
    report.source = str(repo)
    reason = paths.dangerous_root_reason(repo)
    if reason:
        return _refuse(report, reason)

    try:
        state = gitsafe.inspect(repo)
    except DocsError as exc:
        return _refuse(report, str(exc))
    if state.is_git and state.dirty:
        return _refuse(report, "the working tree has uncommitted changes; commit or stash them first")
    report.commit = state.head

    root = tree.find_docs_root(repo, docs_root)
    if root is None or not root.is_dir():
        report.proposal = _candidates(repo, None, None)
        return _refuse(report, "no unit docs found (looked for docs/units and specs)"
                       + ("; non-conforming docs were listed as a proposal" if report.proposal else ""))
    report.docs_root = root.relative_to(repo).as_posix() if root != repo and repo in root.parents else str(root)
    t = tree.load(repo, root)
    report.findings = check.check(t, trusted_extractors=False)
    report.proposal = _candidates(repo, root, t)
    if not report.ok:
        return report
    if not t.units or t.root_id is None:
        return _refuse(report, "the docs tree has no project unit")

    existing = _find_project(store, str(repo))
    if dry_run:
        report.project_id = existing["id"] if existing else ""
        _plan(store, t, existing, report)
        return report

    root_unit = t.units[t.root_id]
    date = today or datetime.now(timezone.utc).strftime("%Y%m%d")
    import_meta = {"source": str(repo), "docs_root": report.docs_root, "commit": state.head,
                   "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if existing is None:
        project_id = store.create_project(
            name or root_unit.title, markdown.summary(root_unit.functional.body) if root_unit.functional else "",
            output_root=output_root, settings={"import": import_meta, "intake_complete": True, "clarified": True})
        # Imported projects start paused: the runner must not start spec or build jobs on a foreign repo
        # until the owner reviews the import and resumes it.
        store.set_project_status(project_id, "paused")
        report.notes.append("the project starts paused; resume it to let the runner plan jobs")
    else:
        project_id = existing["id"]
    report.project_id = project_id
    _apply(store, t, project_id, report)

    project = store.get_project(project_id) or {}
    settings = dict(project.get("settings") or {})
    previous = dict(settings.get("import") or {})
    branch = previous.get("branch", "")
    if state.is_git and state.head and not branch:
        branch = f"nai/import-{date}"
        try:
            gitsafe.ensure_branch(repo, branch, state.head)
        except DocsError as exc:
            report.notes.append(f"import branch not created: {exc}")
            branch = ""
    report.branch = branch
    settings["import"] = {**previous, **import_meta, **({"branch": branch} if branch else {})}
    if settings != (project.get("settings") or {}):
        store.update_project(project_id, settings=settings)
    store.add_artifact(project_id, "report", json.dumps(report.to_dict(), indent=1, sort_keys=True),
                       filename="import-report.json")
    if report.proposal:
        # Non-conforming docs are never ingested; they wait here for the owner to map them (or not).
        store.add_artifact(project_id, "report", json.dumps(
            {"status": "pending", "kind": "non-conforming-docs", "files": report.proposal,
             "action": "map into unit docs (nai docs scaffold) or ignore; nothing was ingested from them"},
            indent=1, sort_keys=True), filename="import-proposal.json")
    store.record_event(project_id, "project.imported",
                       f"Imported unit docs from {repo}: {len(report.created)} created, {len(report.updated)} "
                       f"updated, {len(report.unchanged)} unchanged",
                       data={"created": report.created, "updated": report.updated, "orphaned": report.orphaned,
                             "commit": state.head})
    return report


def _hashes(unit: Unit) -> dict[str, str]:
    return {kind: markdown.normalized_hash(d.body) for kind, d in sorted(unit.docs.items())}


def _plan(store: Any, t: DocTree, existing: dict[str, Any] | None, report: ImportReport) -> None:
    for unit in t.walk():
        node = store.node_by_doc_id(existing["id"], unit.id) if existing else None
        if node is None:
            report.created.append(unit.id)
        elif (node.get("doc_hashes") or {}) == _hashes(unit):
            report.unchanged.append(unit.id)
        else:
            report.updated.append(unit.id)
    if existing:
        report.orphaned = _orphans(store, existing["id"], t)


def _orphans(store: Any, project_id: str, t: DocTree) -> list[str]:
    return sorted(n["doc_id"] for n in store.list_all_nodes(project_id)
                  if n.get("doc_id") and n["doc_id"] not in t.units)


def _apply(store: Any, t: DocTree, project_id: str, report: ImportReport) -> None:
    node_of: dict[str, str] = {}
    names_by_parent: dict[str | None, set[str]] = {}
    for node in store.list_all_nodes(project_id):
        names_by_parent.setdefault(node.get("parent_id"), set()).add(node["name"])
    for unit in t.walk():
        parent_node = node_of.get(unit.parent) if unit.parent else None
        hashes = _hashes(unit)
        node = store.node_by_doc_id(project_id, unit.id)
        if node is None:
            taken = names_by_parent.setdefault(parent_node, set())
            node_id = store.create_node(
                project_id, _node_name(unit, taken), LEVEL_KIND[unit.level], parent_id=parent_node,
                objective=markdown.summary(unit.functional.body) if unit.functional else unit.title,
                spec_text=spec_text_for_unit(unit), contract=contract_for_unit(unit), settings=_settings(unit))
            report.created.append(unit.id)
        else:
            node_id = node["id"]
            if (node.get("doc_hashes") or {}) == hashes and node.get("parent_id") == parent_node:
                node_of[unit.id] = node_id
                report.unchanged.append(unit.id)
                continue
            store.update_node_spec(node_id, spec_text_for_unit(unit))
            store.update_node_contract(node_id, contract_for_unit(unit))
            store.update_node_settings(node_id, _settings(unit))
            current = store.get_node(node_id) or {}
            if current.get("status") in STALE_FROM:
                try:
                    store.transition_node_status(node_id, "stale", note="Imported unit docs changed")
                except Exception as exc:  # noqa: BLE001 - reported, the import itself still succeeds
                    report.notes.append(f"{unit.id}: could not mark stale: {exc}")
            report.updated.append(unit.id)
        node_of[unit.id] = node_id
        requirements = markdown.requirements(unit.functional.body) if unit.functional else []
        store.replace_requirements(node_id, [{"id": rid, "text": text} for rid, text in requirements])
        store.set_node_doc(node_id, unit.id, hashes)
    for unit in t.walk():
        siblings = [node_of[u] for u in unit.uses if u in t.units and t.units[u].parent == unit.parent
                    and u in node_of]
        current = store.get_node(node_of[unit.id]) or {}
        if sorted(current.get("depends_on") or []) == sorted(siblings):
            continue
        try:
            store.set_node_dependencies(node_of[unit.id], siblings)
        except Exception as exc:  # noqa: BLE001 - e.g. a dependency cycle; recorded, uses stay in settings
            report.notes.append(f"{unit.id}: sibling dependencies not recorded: {exc}")
    report.orphaned = _orphans(store, project_id, t)


def node_for_unit(store: Any, project_id: str, unit: Unit, single_app: bool) -> tuple[dict[str, Any] | None, str]:
    """The node that backs *unit*, and the prefix its doc-hash keys carry.

    A single-application project's root backs two units: the application unit under its own ``doc_id`` and
    the project unit, whose hashes are kept under ``project.*`` (design section 2.1, as built in Phase 6b).
    Returns ``(None, "")`` for a unit with no node in the store.
    """
    from . import emit

    node = store.node_by_doc_id(project_id, unit.id)
    if node is None and single_app and unit.level == "project":
        roots = store.list_nodes(project_id, parent_id=None) or []
        return (roots[0] if roots else None), emit.PROJECT_PREFIX
    return node, ""


def _strip_heading(body: str) -> str:
    """A project functional body without its leading ``# Title`` line (the rest is the brief)."""
    lines = body.strip().splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines).strip()


def sync_project(store: Any, project: dict[str, Any]) -> list[str]:
    """Re-ingest a generated project's unit docs that changed outside the runner (docs are canonical).

    For each unit whose docs' normalised hashes differ from those recorded at the last write: a changed
    functional doc becomes the node's spec_text, a changed interface doc's contract block becomes its
    contract, and the store's own hash/stale rules decide what that means for status (exactly as a dashboard
    edit does). Units without a node, and docs that do not parse, are left alone. Returns the changed ids."""
    from . import emit

    workspace = project.get("workspace_path")
    if not workspace:
        return []
    root = Path(workspace) / emit.DOCS_DIR
    if not root.is_dir():
        return []
    t = tree.load(Path(workspace), root)
    changed: list[str] = []
    single = bool(getattr(store, "project_single_app", lambda _pid: False)(project["id"]))
    for unit in sorted(t.units.values(), key=lambda u: u.id):
        node, prefix = node_for_unit(store, project["id"], unit, single)
        if node is None:
            continue
        new = {prefix + kind: markdown.normalized_hash(doc.body) for kind, doc in sorted(unit.docs.items())}
        old = node.get("doc_hashes") or {}
        diff = sorted(kind[len(prefix):] for kind, value in new.items() if old.get(kind) != value)
        if not diff:
            continue
        functional = unit.docs.get("functional")
        if prefix:
            if "functional" in diff and functional is not None:
                brief = _strip_heading(functional.body)
                if brief != str(project.get("brief") or "").strip():
                    store.update_project(project["id"], brief=brief)
        else:
            if "functional" in diff and functional is not None:
                body = functional.body.strip() + "\n"
                if body.strip() != str(node.get("spec_text") or "").strip():
                    store.update_node_spec(node["id"], body)
            interface = unit.docs.get("interface")
            if "interface" in diff and interface is not None:
                contract = emit.contract_from_body(interface.body)
                if contract is not None and contract != (node.get("contract") or {}):
                    store.update_node_contract(node["id"], contract)
        current = store.get_node(node["id"]) or node
        store.set_node_doc(node["id"], str(current.get("doc_id") or unit.id), {**(current.get("doc_hashes") or {}), **new})
        store.record_event(project["id"], "docs.ingested", f"Unit docs changed outside the runner: {', '.join(diff)}",
                           node_id=node["id"], data={"unit": unit.id, "docs": diff})
        changed.append(unit.id)
    if t.root_id is not None:
        from . import index as index_mod
        from .model import INDEX_FILE

        expected = index_mod.render(tree.load(Path(workspace), root)) if changed else index_mod.render(t)
        path = root / INDEX_FILE
        if not path.is_file() or path.read_text(encoding="utf-8") != expected:
            paths.write_atomic(path, expected, root=Path(workspace))
    return changed
