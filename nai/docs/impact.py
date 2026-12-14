"""``nai docs impact``: change-impact planning for unit docs (design section 10).

Deliberately narrow: it reports, it does not act. No issue tracking, boards, assignment or notifications.

1. **Changed units.** A unit's doc hashes at the target state (the working tree, or a git revision) are
   compared with the hashes recorded when the unit was last ingested (``nodes.doc_hashes_json``).
2. **Impact set.** The changed units' new spec text and contract are handed to the store's own STO-5 hash
   rule (``Store.project_hash_preview``), so only *interface* changes ripple to dependents and to a changed
   unit's children (a child's hash includes its parent's contract). Callers come from the docs' ``uses``
   edges, which can cross subtrees where a store dependency cannot. An ancestor edited while none of its
   interface blocks changed is reported as a change-rule violation (design section 7.3).
3. **Tasks.** One per affected unit: its requirements, its pack (``--changing-interface`` when the unit's own
   interface changed) and the pack's token count. A task may carry an external link and nothing else.
4. **Requests.** With ``--request`` the reasoner receives only ``INDEX.md`` plus the request (X1, structured
   output) and returns unit ids. That list is a *proposal* shown to the owner; the deterministic steps then
   run over the requested units. Nothing is written to the store either way.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import index, markdown, pack
from .ingest import contract_for_unit, node_for_unit, spec_text_for_unit
from .model import DocsError, Unit
from .tree import DocTree

PROPOSAL_TAG = "docs-impact-request"
#: Model answer schema for a natural-language request: a list of unit ids and nothing it can act on.
REQUEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "units": {"type": "array", "items": {"type": "string", "maxLength": 128}, "maxItems": 40},
        "reason": {"type": "string", "maxLength": 2000},
    },
    "required": ["units"],
    "additionalProperties": False,
}


@dataclass
class Change:
    """A unit whose docs differ from the ingested state."""

    unit: str
    node_id: str
    level: str
    title: str
    kinds: list[str] = field(default_factory=list)          # doc kinds whose hash changed (or disappeared)
    is_new: bool = False

    @property
    def interface_changed(self) -> bool:
        return "interface" in self.kinds

    def to_dict(self) -> dict[str, Any]:
        return {"unit": self.unit, "node_id": self.node_id, "level": self.level, "title": self.title,
                "kinds": self.kinds, "interface_changed": self.interface_changed, "new": self.is_new}


@dataclass
class Affected:
    """A unit the change ripples to, and why."""

    unit: str
    node_id: str
    reason: str             # parent-interface | dependency-interface | caller
    via: str = ""
    old_hash: str = ""
    new_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"unit": self.unit, "node_id": self.node_id, "reason": self.reason, "via": self.via,
                "old_hash": self.old_hash, "new_hash": self.new_hash}


@dataclass
class Task:
    unit: str
    node_id: str
    level: str
    title: str
    reason: str
    requirements: list[dict[str, str]] = field(default_factory=list)
    pack_tokens: int = 0
    changing_interface: bool = False
    external_link: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"unit": self.unit, "node_id": self.node_id, "level": self.level, "title": self.title,
                "reason": self.reason, "requirements": self.requirements, "pack_tokens": self.pack_tokens,
                "changing_interface": self.changing_interface, "external_link": self.external_link}


@dataclass
class Violation:
    unit: str
    node_id: str
    kinds: list[str]
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {"unit": self.unit, "node_id": self.node_id, "kinds": self.kinds, "message": self.message}


@dataclass
class ImpactReport:
    project_id: str = ""
    project_name: str = ""
    repo: str = ""
    docs_root: str = ""
    base: str = ""                     # what the target state is compared with ("ingested at ...")
    target: str = ""                   # "working tree" or a git revision
    changed: list[Change] = field(default_factory=list)
    affected: list[Affected] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    proposal: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def total_tokens(self) -> int:
        return sum(t.pack_tokens for t in self.tasks)

    def to_dict(self) -> dict[str, Any]:
        return {"project_id": self.project_id, "project": self.project_name, "repo": self.repo,
                "docs_root": self.docs_root, "base": self.base, "target": self.target,
                "changed": [c.to_dict() for c in self.changed],
                "affected": [a.to_dict() for a in self.affected],
                "removed": self.removed,
                "violations": [v.to_dict() for v in self.violations],
                "tasks": [t.to_dict() for t in self.tasks],
                "proposal": self.proposal, "notes": self.notes, "errors": self.errors,
                "total_tokens": self.total_tokens}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=1, sort_keys=True)

    def table(self) -> str:
        """The human report: what changed, what it affects, what each task costs."""
        lines = [f"project: {self.project_name or '-'} ({self.project_id or '-'})",
                 f"docs:    {self.docs_root or '-'}",
                 f"base:    {self.base or '-'}   target: {self.target or '-'}", ""]
        if self.changed:
            lines.append("changed units (docs differ from the ingested state):")
            width = max(len(c.unit) for c in self.changed)
            for c in self.changed:
                mark = "new" if c.is_new else ("interface" if c.interface_changed else "prose")
                lines.append(f"  {c.unit:{width}}  {c.level:11}  {mark:9}  {', '.join(c.kinds)}")
        else:
            lines.append("changed units: none")
        lines.append("")
        if self.affected:
            lines.append("affected units (their content hash would change, or they call a changed unit):")
            width = max(len(a.unit) for a in self.affected)
            for a in self.affected:
                via = f" via {a.via}" if a.via else ""
                lines.append(f"  {a.unit:{width}}  {a.reason}{via}")
        else:
            lines.append("affected units: none")
        if self.removed:
            lines.append("")
            lines.append("units in the store whose docs are gone (left untouched): " + ", ".join(self.removed))
        if self.violations:
            lines.append("")
            lines.append("change-rule violations (an ancestor edited although none of its interface blocks "
                         "changed):")
            lines += [f"  {v.unit}: {v.message}" for v in self.violations]
        if self.proposal:
            lines.append("")
            lines.append("proposal from the request (not acted on; the owner decides): " + ", ".join(self.proposal))
        lines.append("")
        if self.tasks:
            width = max(len(t.unit) for t in self.tasks)
            lines.append(f"tasks ({len(self.tasks)}, {self.total_tokens} tokens of packs):")
            lines.append(f"  {'unit':{width}}  {'reason':22}  {'reqs':>4}  {'tokens':>6}  interface")
            for t in self.tasks:
                lines.append(f"  {t.unit:{width}}  {t.reason:22}  {len(t.requirements):4}  {t.pack_tokens:6}  "
                             + ("changing" if t.changing_interface else "-"))
                if t.external_link:
                    lines.append(f"  {'':{width}}  {t.external_link}")
        else:
            lines.append("tasks: none")
        if self.notes or self.errors:
            lines.append("")
            lines += [f"note: {n}" for n in self.notes]
            lines += [f"ERROR: {e}" for e in self.errors]
        return "\n".join(lines)


# --------------------------------------------------------------------------- locating the docs
def docs_location(project: dict[str, Any]) -> tuple[Path, Path] | None:
    """``(repo root, docs root)`` for a project's unit docs, or None when it has none.

    An imported project keeps its docs in the source repository (canonical there, design section 8.2);
    a generated project keeps them under ``<project root>/specs``.
    """
    meta = dict((project.get("settings") or {}).get("import") or {})
    if meta.get("source"):
        repo = Path(str(meta["source"])).expanduser()
        root = Path(str(meta.get("docs_root") or "."))
        return repo, (root if root.is_absolute() else repo / root)
    workspace = project.get("workspace_path")
    if workspace:
        repo = Path(str(workspace))
        return repo, repo / "specs"
    return None


def find_project(store: Any, repo: Path, project_id: str | None = None) -> dict[str, Any]:
    """The project backed by *repo* (its import source or its own workspace), or the one named by id."""
    if project_id:
        project = store.get_project(project_id)
        if project is None:
            raise DocsError(f"no project {project_id!r} in the store")
        return project
    wanted = str(repo)
    for project in store.list_projects():
        if ((project.get("settings") or {}).get("import") or {}).get("source") == wanted:
            return project
        if str(project.get("workspace_path") or "") == wanted:
            return project
    raise DocsError(f"no N-AI project is backed by {wanted}; import it first with "
                    f"`nai project import {wanted}` (or name one with --project)")


# --------------------------------------------------------------------------- changed units
def _current_hashes(unit: Unit) -> dict[str, str]:
    return {kind: markdown.normalized_hash(doc.body) for kind, doc in sorted(unit.docs.items())}


def _diff_kinds(stored: dict[str, str], current: dict[str, str], prefix: str) -> list[str]:
    """Doc kinds whose hash differs from the ingested state (and kinds the unit no longer has)."""
    changed = {kind for kind, value in current.items() if stored.get(prefix + kind) != value}
    for key in stored:
        if not key.startswith(prefix):
            continue
        kind = key[len(prefix):]
        if "." in kind:
            # Another unit's namespaced keys on the same node (a single-app root also holds `project.*`).
            continue
        if kind not in current:
            changed.add(kind)
    return sorted(changed)


def _override(unit: Unit, kinds: list[str]) -> dict[str, Any]:
    """The spec text and/or contract a re-ingest of *unit* would store (see ``ingest._apply``)."""
    override: dict[str, Any] = {}
    if "functional" in kinds or "design" in kinds:
        override["spec_text"] = spec_text_for_unit(unit)
    if "interface" in kinds:
        override["contract"] = contract_for_unit(unit)
    return override


def _requirements(unit: Unit) -> list[dict[str, str]]:
    doc = unit.functional
    if doc is None:
        return []
    return [{"id": rid, "text": text} for rid, text in markdown.requirements(doc.body)]


@dataclass
class _Units:
    """The tree's units mapped to their backing nodes (one pass; used by every step below)."""

    node_of: dict[str, dict[str, Any]] = field(default_factory=dict)   # unit id -> node
    prefix_of: dict[str, str] = field(default_factory=dict)            # unit id -> doc-hash key prefix
    unit_of_node: dict[str, str] = field(default_factory=dict)         # node id -> unit id
    matched: set[str] = field(default_factory=set)                     # every node id backing a unit


def _units(tree: DocTree, store: Any, project: dict[str, Any]) -> _Units:
    single = bool(store.project_single_app(project["id"]))
    mapped = _Units()
    for unit in tree.walk():
        node, prefix = node_for_unit(store, project["id"], unit, single)
        mapped.node_of[unit.id] = node or {}
        mapped.prefix_of[unit.id] = prefix
        if node is not None:
            mapped.matched.add(node["id"])
            if not prefix:
                # A prefixed unit (a single-app project's project unit) has no node of its own.
                mapped.unit_of_node.setdefault(node["id"], unit.id)
    return mapped


def changed_units(tree: DocTree, mapped: _Units) -> tuple[list[Change], dict[str, Any], dict[str, str]]:
    """Changed units, the store overrides they imply, and the node id of every changed unit with a node."""
    changed: list[Change] = []
    overrides: dict[str, Any] = {}
    changed_nodes: dict[str, str] = {}
    for unit in tree.walk():
        node = mapped.node_of[unit.id]
        current = _current_hashes(unit)
        if not node:
            changed.append(Change(unit.id, "", unit.level, unit.title, sorted(current), is_new=True))
            continue
        prefix = mapped.prefix_of[unit.id]
        kinds = _diff_kinds(node.get("doc_hashes") or {}, current, prefix)
        if not kinds:
            continue
        changed.append(Change(unit.id, "" if prefix else node["id"], unit.level, unit.title, kinds))
        if prefix:
            # A single-application project's project unit has no node of its own: its brief lives on the
            # project, not in the root node's spec text, so it contributes no STO-5 override.
            continue
        changed_nodes[node["id"]] = unit.id
        override = _override(unit, kinds)
        if override:
            overrides[node["id"]] = override
    return changed, overrides, changed_nodes


# --------------------------------------------------------------------------- the report
def plan(tree: DocTree, store: Any, project: dict[str, Any], *, target: str = "working tree",
         request: str | None = None, client: Any = None, external_link: str = "") -> ImpactReport:
    """Build the change-impact report for one project (see the module docstring)."""
    report = ImpactReport(project_id=project["id"], project_name=str(project.get("name") or ""),
                          repo=str(tree.repo_root), docs_root=str(tree.docs_root), target=target)
    commit = str(((project.get("settings") or {}).get("import") or {}).get("commit") or "")
    report.base = f"ingested at {commit[:12]}" if commit else "ingested state"

    mapped = _units(tree, store, project)
    changed, overrides, changed_nodes = changed_units(tree, mapped)
    report.changed = changed
    report.removed = sorted(str(n.get("doc_id")) for n in store.list_all_nodes(project["id"])
                            if n.get("doc_id") and n["id"] not in mapped.matched)

    affected_units: dict[str, str] = {}
    if overrides or changed_nodes:
        preview: dict[str, dict[str, str]] = {}
        try:
            preview = store.project_hash_preview(project["id"], overrides)
        except Exception as exc:  # noqa: BLE001 - report the failure, keep the changed units
            report.errors.append(f"store hash preview failed: {type(exc).__name__}: {exc}")
        nodes = {n["id"]: n for n in store.list_all_nodes(project["id"])}
        for node_id, hashes in sorted(preview.items()):
            if node_id in changed_nodes:
                continue
            reason, via = _reason(nodes, node_id, changed_nodes, mapped.unit_of_node)
            unit_id = mapped.unit_of_node.get(node_id, "")
            report.affected.append(Affected(unit_id, node_id, reason, via,
                                            old_hash=hashes.get("old", ""), new_hash=hashes.get("new", "")))
            if unit_id:
                affected_units.setdefault(unit_id, reason)

    # Callers come from the docs' `uses` edges: they may cross subtrees, where a store dependency cannot go.
    for change in report.changed:
        if not change.interface_changed:
            continue
        for caller in tree.callers(change.unit):
            node = mapped.node_of.get(caller) or {}
            if caller in affected_units or caller == change.unit or node.get("id") in changed_nodes:
                continue
            affected_units[caller] = "caller"
            report.affected.append(Affected(caller, str(node.get("id") or ""), "caller", change.unit))

    report.violations = _violations(tree, report.changed)

    if request:
        report.proposal, notes, error = propose_units(tree, request, client)
        report.notes.extend(notes)
        if error:
            report.errors.append(error)

    report.tasks = _tasks(tree, report, affected_units, external_link)
    return report


def _reason(nodes: dict[str, dict[str, Any]], node_id: str, changed_nodes: dict[str, str],
            unit_of_node: dict[str, str]) -> tuple[str, str]:
    """(reason, via) for one affected node: its parent's or a dependency's contract changed."""
    node = nodes.get(node_id) or {}
    parent_id = str(node.get("parent_id") or "")
    if parent_id in changed_nodes:
        return "parent-interface", changed_nodes[parent_id]
    for dependency in node.get("depends_on") or []:
        if dependency in changed_nodes:
            return "dependency-interface", changed_nodes[dependency]
    # Reached through a chain: name the nearest changed ancestor, else the first changed unit.
    seen: set[str] = set()
    while parent_id and parent_id not in seen:
        if parent_id in changed_nodes:
            return "interface", changed_nodes[parent_id]
        seen.add(parent_id)
        parent_id = str((nodes.get(parent_id) or {}).get("parent_id") or "")
    via = changed_nodes[sorted(changed_nodes)[0]] if changed_nodes else ""
    return "interface", via


def _violations(tree: DocTree, changed: list[Change]) -> list[Violation]:
    """The change rule (design 7.3): an ancestor edited although none of its interface blocks changed.

    The project unit is exempt: its functional and design docs hold the brief, the goals and the environment
    constraints by definition (design section 3.7), so a project-level prose edit is not a misplaced child
    fact.
    """
    out: list[Violation] = []
    for change in changed:
        unit = tree.units.get(change.unit)
        if unit is None or not unit.children or change.interface_changed or unit.level == "project":
            continue
        out.append(Violation(change.unit, change.node_id, change.kinds,
                             f"changed {', '.join(change.kinds)} but not its interface; the fact belongs to "
                             f"one of: {', '.join(sorted(unit.children))}"))
    return out


def _tasks(tree: DocTree, report: ImpactReport, affected: dict[str, str], external_link: str) -> list[Task]:
    """One task per changed or affected unit, in tree order, with requirements and pack size."""
    reasons = dict(affected)
    for change in report.changed:
        reasons[change.unit] = "changed" + (" (interface)" if change.interface_changed else "")
    for unit_id in report.proposal:
        if unit_id in tree.units:
            reasons.setdefault(unit_id, "requested")
    interface_changed = {c.unit for c in report.changed if c.interface_changed}
    node_of = {c.unit: c.node_id for c in report.changed}
    for item in report.affected:
        node_of.setdefault(item.unit, item.node_id)

    tasks: list[Task] = []
    for unit in tree.walk():
        if unit.id not in reasons:
            continue
        changing = unit.id in interface_changed
        tokens = 0
        try:
            tokens = pack.build(tree, unit.id, changing_interface=changing).tokens
        except DocsError as exc:
            report.notes.append(f"{unit.id}: no pack ({exc})")
        tasks.append(Task(unit.id, node_of.get(unit.id, ""), unit.level, unit.title, reasons[unit.id],
                          _requirements(unit), tokens, changing, external_link))
    return tasks


# --------------------------------------------------------------------------- natural-language requests
def propose_units(tree: DocTree, request: str, client: Any) -> tuple[list[str], list[str], str]:
    """Ask the reasoner which units a request touches. The answer is a proposal; nothing is written.

    The model sees only ``INDEX.md`` and the request (design section 10, step 4) and answers through the
    structured-output seam (X1), so its answer is a schema-validated list of unit ids. Returns
    ``(unit ids, notes, error)``: a failure to get an answer is an error, while an empty or partly unknown
    answer is only noted.
    """
    from .. import promptstore
    from ..structured import StructuredOutputError, call_structured_json

    if client is None:
        return [], [], "--request needs a model client"
    prompt = promptstore.get("docs_impact_request")
    messages = [{"role": "system", "content": prompt.text},
                {"role": "user", "content": _data_block("index.md", index.render(tree))
                 + "\n\n" + _data_block("request", request)}]
    try:
        answer = call_structured_json(client, "reasoner", messages, REQUEST_SCHEMA, tag=PROPOSAL_TAG,
                                      meta={"prompts": [prompt.id]})
    except StructuredOutputError as exc:
        return [], [], f"the request was not understood: {exc}"
    notes: list[str] = []
    proposed: list[str] = []
    for raw in answer.get("units") or []:
        unit_id = str(raw).strip()
        if unit_id in tree.units:
            if unit_id not in proposed:
                proposed.append(unit_id)
        elif unit_id:
            notes.append(f"the request model named {unit_id!r}, which is not a unit; ignored")
    if not proposed:
        notes.append("the request model named no known unit")
    return proposed, notes, ""


def _data_block(title: str, text: str) -> str:
    """Wrap untrusted text in the pack's data delimiters (design section 9.1)."""
    attrs = json.dumps({"source": title}, sort_keys=True)
    return f"## {title}\n{pack.DATA_OPEN} {attrs}>>>\n{pack.escape(text.strip())}\n{pack.DATA_CLOSE}"
