"""Projects, nodes, requirements, test records, hashing and status transitions."""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .. import layout, manifest, paths
from ._base import StoreBase
from ._common import (
    _ALLOWED_TRANSITIONS,
    HASH_DESIGN_STATUSES,
    NODE_KINDS,
    NODE_STATUSES,
    PROJECT_STATUSES,
    _decode_json,
    _json_object,
    _validated_language,
    canonical_json,
    new_id,
    utc_now,
)
from .errors import DependencyCycleError, DependencyError, InvalidTransition, StoreError
from .hashing import content_hash, sha1_text


class ProjectsMixin(StoreBase):
    """Project and node lifecycle, dependencies, hashing and status transitions."""

    # ------------------------------------------------------------------
    # Projects and nodes
    # ------------------------------------------------------------------
    def create_project(
        self,
        name: str,
        brief: str = "",
        workspace_path: str | Path | None = None,
        *,
        settings: dict[str, Any] | None = None,
        project_id: str | None = None,
        output_root: str | Path | None = None,
    ) -> str:
        project_id = project_id or new_id()
        settings_obj = dict(settings or {})
        # The language adapter is selected by settings.language; Python is the
        # historical default. Unsupported ids are rejected here so every caller
        # (CLI, web, eval harness, tests) is covered by one check.
        settings_obj["language"] = _validated_language(settings_obj)
        if not self._has_column("projects", "slug"):
            # Pre-0006 schema (migration tests): keep the historical behaviour.
            workspace = Path(workspace_path).expanduser().resolve() if workspace_path else (
                self.db_path.parent / "workspaces" / project_id
            )
            workspace.mkdir(parents=True, exist_ok=True)
            with self._transaction() as conn:
                conn.execute(
                    """INSERT INTO projects(id, name, brief, workspace_path, status, created_at, settings_json)
                       VALUES (?, ?, ?, ?, 'active', ?, ?)""",
                    (project_id, name, brief, str(workspace), utc_now(), _json_object(settings_obj, "settings")),
                )
                self._insert_event(conn, project_id, event_type="project.created", message=f"Project '{name}' created")
            return project_id
        if workspace_path is not None:
            # Backward-compatible explicit project root (legacy callers/tests).
            workspace = Path(workspace_path).expanduser().resolve()
            output_root_path = workspace.parent
            if self.conn.execute("SELECT 1 FROM projects WHERE workspace_path=?", (str(workspace),)).fetchone():
                raise StoreError(f"workspace already belongs to a project: {workspace}")
            existing = {row["slug"] for row in self.conn.execute(
                "SELECT slug FROM projects WHERE output_root=?", (str(output_root_path),)
            ).fetchall() if row["slug"]}
            slug = layout.unique_slug(workspace.name, existing)
            legacy = True
        else:
            output_root_path = paths.resolve_output_root(
                output_root, settings=settings_obj, db_path=self.db_path,
            )
            existing = {row["slug"] for row in self.conn.execute(
                "SELECT slug FROM projects WHERE output_root=?", (str(output_root_path),)
            ).fetchall() if row["slug"]}
            try:
                existing |= {child.name for child in output_root_path.iterdir()}
            except OSError:
                pass
            slug = layout.unique_slug(name, existing)
            workspace = layout.project_root(output_root_path, slug)
            legacy = False

        reason = paths.dangerous_root_reason(workspace)
        if reason:
            raise paths.LayoutError(reason)
        if legacy:
            workspace.mkdir(parents=True, exist_ok=True)
            if paths.read_marker(workspace) is None:
                paths.write_marker(workspace, project_id=project_id, slug=slug, name=name)
        else:
            workspace = paths.prepare_project_dir(
                output_root_path, slug, project_id=project_id, name=name,
            )
        if not layout.manifest_path(workspace).exists():
            manifest.write(workspace, {})

        with self._transaction() as conn:
            conn.execute(
                """INSERT INTO projects(id, name, brief, workspace_path, slug, output_root,
                                         status, created_at, settings_json)
                   VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
                (project_id, name, brief, str(workspace), slug, str(output_root_path),
                 utc_now(), _json_object(settings_obj, "settings")),
            )
            self._insert_event(
                conn, project_id, event_type="project.created",
                message=f"Project '{name}' created",
                data={"slug": slug, "output_root": str(output_root_path), "workspace_path": str(workspace)},
            )
        return project_id

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if row is None:
            return None
        item = dict(row)
        _decode_json(item, "settings_json", "settings")
        return item

    def list_projects(self, *, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            rows = self.conn.execute("SELECT * FROM projects WHERE status=? ORDER BY created_at, id", (status,)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM projects ORDER BY created_at, id").fetchall()
        out = []
        for row in rows:
            item = dict(row)
            _decode_json(item, "settings_json", "settings")
            out.append(item)
        return out

    def update_project(
        self,
        project_id: str,
        *,
        name: str | None = None,
        brief: str | None = None,
        workspace_path: str | Path | None = None,
        status: str | None = None,
        settings: dict[str, Any] | None = None,
    ) -> None:
        current = self.get_project(project_id)
        if current is None:
            raise KeyError(f"unknown project: {project_id}")
        if settings is not None and "language" in settings:
            settings = dict(settings)
            settings["language"] = _validated_language(settings)
        values = {
            "name": name if name is not None else current["name"],
            "brief": brief if brief is not None else current["brief"],
            "workspace_path": str(Path(workspace_path).expanduser().resolve()) if workspace_path is not None else current["workspace_path"],
            "status": status if status is not None else current["status"],
            "settings_json": _json_object(settings, "settings") if settings is not None else canonical_json(current["settings"]),
        }
        if values["status"] not in PROJECT_STATUSES:
            raise ValueError(f"invalid project status: {values['status']}")
        with self._transaction() as conn:
            conn.execute(
                "UPDATE projects SET name=?, brief=?, workspace_path=?, status=?, settings_json=? WHERE id=?",
                (values["name"], values["brief"], values["workspace_path"], values["status"], values["settings_json"], project_id),
            )
            self._insert_event(conn, project_id, event_type="project.updated", message="Project details updated")
        if values["name"] != current["name"] or values["brief"] != current["brief"]:
            # A single-application project's project unit shows the name and brief.
            for root in self.list_nodes(project_id, parent_id=None):
                self.refresh_unit_docs(root["id"])

    def set_project_status(self, project_id: str, status: str) -> None:
        """Single validated entry point for owner/runtime project lifecycle changes."""
        if status not in PROJECT_STATUSES:
            raise ValueError(f"invalid project status: {status}")
        self.update_project(project_id, status=status)

    def update_project_status(self, project_id: str, status: str) -> None:
        """BLD-12 alias used by the build pipeline after root integration passes."""
        self.set_project_status(project_id, status)

    def find_project(self, query: str) -> dict[str, Any] | None:
        """Resolve a project by id, slug or name (id wins, then slug, then name)."""
        for column in ("id", "slug"):
            row = self.conn.execute(f"SELECT id FROM projects WHERE {column}=?", (query,)).fetchone()
            if row is not None:
                return self.get_project(row["id"])
        row = self.conn.execute(
            "SELECT id FROM projects WHERE lower(name)=lower(?) ORDER BY created_at, id LIMIT 1", (query,)
        ).fetchone()
        return self.get_project(row["id"]) if row is not None else None

    def update_node_name(self, node_id: str, name: str) -> None:
        """Rename a node without changing its slug or moving any files."""
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError("node name must be lowercase-hyphenated")
        row = self.conn.execute("SELECT project_id, name FROM nodes WHERE id=?", (node_id,)).fetchone()
        if row is None:
            raise KeyError(f"unknown node: {node_id}")
        if row["name"] == name:
            return
        with self._transaction() as conn:
            conn.execute("UPDATE nodes SET name=?, updated_at=? WHERE id=?", (name, utc_now(), node_id))
            self._insert_event(
                conn, row["project_id"], node_id=node_id, event_type="node.renamed",
                message=f"Node renamed from '{row['name']}' to '{name}'",
                data={"old_name": row["name"], "new_name": name},
            )

    def relocate_project(self, project_id: str, new_output_root: str | Path, *, force: bool = False) -> Path:
        """Move a project tree to ``<new_output_root>/<slug>`` after manifest verification."""
        project = self.get_project(project_id)
        if project is None:
            raise KeyError(f"unknown project: {project_id}")
        current = Path(project["workspace_path"]).expanduser().resolve()
        root = paths.validate_output_root(new_output_root)
        target = layout.project_root(root, str(project["slug"]))
        if target == current:
            return current
        reason = paths.dangerous_root_reason(target)
        if reason:
            raise paths.LayoutError(reason)
        mismatches = manifest.verify(current)
        if mismatches and not force:
            details = ", ".join(f"{m.relpath} ({m.reason})" for m in mismatches[:5])
            raise StoreError(f"manifest verification failed; refusing to relocate: {details}")
        if mismatches and force:
            for item in mismatches:
                manifest.force_accept(current, item.relpath)
        if target.is_symlink():
            raise StoreError(f"relocation target must not be a symlink: {target}")
        if target.exists():
            if any(target.iterdir()):
                raise StoreError(f"relocation target is not empty: {target}")
            target.rmdir()
        shutil.move(str(current), str(target))
        with self._transaction() as conn:
            conn.execute(
                "UPDATE projects SET workspace_path=?, output_root=? WHERE id=?",
                (str(target), str(root), project_id),
            )
            self._insert_event(
                conn, project_id, event_type="project.relocated",
                message=f"Project moved to {target}",
                data={"from": str(current), "to": str(target), "output_root": str(root)},
            )
        if paths.read_marker(target) is None:
            paths.write_marker(
                target, project_id=project_id, slug=str(project["slug"]),
                name=str(project.get("name") or ""),
            )
        return target

    def create_node(
        self,
        project_id: str,
        name: str,
        kind: str,
        *,
        parent_id: str | None = None,
        objective: str = "",
        spec_text: str = "",
        contract: dict[str, Any] | None = None,
        depends_on: Sequence[str] = (),
        test_command: str | None = None,
        node_id: str | None = None,
        settings: dict[str, Any] | None = None,
    ) -> str:
        if kind not in NODE_KINDS:
            raise ValueError(f"invalid node kind: {kind}")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError("node name must be lowercase-hyphenated")
        node_id = node_id or new_id()
        now = utc_now()
        contract_json = _json_object(contract if contract is not None else {}, "contract")
        settings_json = _json_object(settings if settings is not None else {}, "settings")
        project = self.get_project(project_id)
        if project is None:
            raise KeyError(f"unknown project: {project_id}")
        with self._transaction() as conn:
            if conn.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone() is None:
                raise KeyError(f"unknown project: {project_id}")
            self._validate_dependencies(conn, project_id, parent_id, node_id, depends_on)
            has_slug = self._has_column("nodes", "slug")
            has_settings = self._has_column("nodes", "settings_json")
            if has_slug:
                siblings = conn.execute(
                    "SELECT slug FROM nodes WHERE project_id=? AND parent_id IS ?",
                    (project_id, parent_id),
                ).fetchall()
                slug = layout.unique_slug(name, [row["slug"] for row in siblings if row["slug"]])
                conn.execute(
                    """INSERT INTO nodes(id, project_id, parent_id, kind, name, objective, spec_text,
                           contract_json, status, attempts, test_command, slug, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'draft', 0, ?, ?, ?, ?)""",
                    (node_id, project_id, parent_id, kind, name, objective, spec_text, contract_json,
                     test_command, slug, now, now),
                )
            else:
                slug = layout.slugify(name)
                conn.execute(
                    """INSERT INTO nodes(id, project_id, parent_id, kind, name, objective, spec_text,
                           contract_json, status, attempts, test_command, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'draft', 0, ?, ?, ?)""",
                    (node_id, project_id, parent_id, kind, name, objective, spec_text, contract_json,
                     test_command, now, now),
                )
            if has_settings:
                conn.execute(
                    "UPDATE nodes SET settings_json=? WHERE id=?", (settings_json, node_id)
                )
            for ordinal, dependency_id in enumerate(depends_on):
                conn.execute(
                    "INSERT INTO node_dependencies(node_id, dependency_node_id, ordinal) VALUES (?, ?, ?)",
                    (node_id, dependency_id, ordinal),
                )
            self._recompute_project_hashes(conn, project_id)
            self._insert_event(conn, project_id, node_id=node_id, event_type="node.created",
                               message=f"Node '{name}' created",
                               data={"kind": kind, "parent_id": parent_id, "slug": slug})
        self.refresh_unit_docs(node_id)
        return node_id

    def get_node(self, node_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM nodes WHERE id=?", (node_id,)).fetchone()
        if row is None:
            return None
        item = dict(row)
        _decode_json(item, "contract_json", "contract")
        if "settings_json" in item:
            _decode_json(item, "settings_json", "settings")
        item.setdefault("settings", {})
        if "doc_hashes_json" in item:
            _decode_json(item, "doc_hashes_json", "doc_hashes")
        item["depends_on"] = [r["dependency_node_id"] for r in self.conn.execute(
            "SELECT dependency_node_id FROM node_dependencies WHERE node_id=? ORDER BY ordinal", (node_id,)
        ).fetchall()]
        item["path"] = self._node_path_for(self.conn, node_id)
        return item

    def list_all_nodes(self, project_id: str) -> list[dict[str, Any]]:
        """Every node of a project, at any depth (``list_nodes`` without a parent returns only roots)."""
        rows = self.conn.execute(
            "SELECT id FROM nodes WHERE project_id=? ORDER BY created_at, id", (project_id,)
        ).fetchall()
        return [node for node in (self.get_node(row["id"]) for row in rows) if node is not None]

    def list_nodes(self, project_id: str, *, parent_id: str | None = None) -> list[dict[str, Any]]:
        if parent_id is None:
            rows = self.conn.execute(
                "SELECT id FROM nodes WHERE project_id=? AND parent_id IS NULL ORDER BY created_at, id", (project_id,)
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT id FROM nodes WHERE project_id=? AND parent_id=? ORDER BY created_at, id", (project_id, parent_id)
            ).fetchall()
        return [self.get_node(row["id"]) for row in rows]

    def refresh_unit_docs(self, node_id: str) -> dict[str, str]:
        """Write the node's unit docs under ``<project root>/specs/`` and record their hashes (docs canonical).

        Called after every store write that changes what the docs show, so the files always reflect the
        runner's state; edits made outside the runner come back through ``nai.docs.ingest.sync_project``.
        A failure to write docs never fails the store operation: it is recorded as a ``docs.write_failed``
        event instead. Returns the hashes written ({} when nothing was written)."""
        from ..docs import emit
        from ..docs.model import DocsError

        node = self.get_node(node_id)
        if node is None or not emit.has_docs(node):
            return {}
        project = self.get_project(node["project_id"])
        if not project or not project.get("workspace_path") or not project.get("slug"):
            return {}
        if (project.get("settings") or {}).get("import"):
            # Imported projects keep their docs in the source repository (canonical there); re-running
            # `nai project import` is how they sync, so N-AI never writes a second copy.
            return {}
        workspace = Path(project["workspace_path"])
        single = self.project_single_app(node["project_id"])
        if node.get("kind") == "application" and node.get("parent_id"):
            root = self.get_node(node["parent_id"]) or {}
            if root and not root.get("parent_id") and root.get("doc_id") != emit.unit_id(project, ""):
                # The first real application: the root stops being the stand-in application unit first, so it
                # releases that doc id and its files before an application (possibly named "app") is written.
                self.refresh_unit_docs(root["id"])
        parent_unit = ""
        if node.get("parent_id"):
            parent = self.get_node(node["parent_id"]) or {}
            parent_unit = emit.unit_id(project, emit.doc_path(parent, single))
        uses = []
        for dep in node.get("depends_on") or []:
            dep_node = self.get_node(dep)
            if dep_node is not None:
                uses.append(emit.unit_id(project, emit.doc_path(dep_node, single)))
        try:
            hashes = emit.write_node_docs(workspace, project, node, parent_unit=parent_unit, uses=uses,
                                          single_app=single)
            owner = self.node_by_doc_id(node["project_id"], emit.unit_id(project, emit.APP_SEGMENT))
            removed = (not single and not node.get("parent_id")
                       and (owner is None or owner["id"] == node_id)
                       and emit.remove_synthetic_app(workspace, project))
        except (OSError, ValueError, DocsError, paths.LayoutError) as exc:
            self.record_event(node["project_id"], "docs.write_failed", f"Unit docs not written: {exc}",
                              node_id=node_id, level="warning")
            return {}
        uid = emit.unit_id(project, emit.doc_path(node, single))
        with self._transaction() as conn:
            conn.execute("UPDATE nodes SET doc_id=?, doc_hashes_json=? WHERE id=?",
                         (uid, _json_object(hashes, "doc hashes"), node_id))
        if removed:
            self.record_event(node["project_id"], "docs.layout_changed",
                              "Project has applications now: the single-application unit docs were removed",
                              node_id=node_id)
        return hashes

    def project_single_app(self, project_id: str) -> bool:
        """True while a project has no `application` node: its root's spec is then the application's."""
        row = self.conn.execute("SELECT 1 FROM nodes WHERE project_id=? AND kind='application' LIMIT 1",
                                (project_id,)).fetchone()
        return row is None

    def set_node_doc(self, node_id: str, doc_id: str, doc_hashes: dict[str, str]) -> None:
        """Link a node to its unit docs: the frontmatter id and each doc's normalised hash at ingest."""
        if not isinstance(doc_id, str) or not doc_id:
            raise ValueError("doc_id must be a non-empty string")
        with self._transaction() as conn:
            updated = conn.execute(
                "UPDATE nodes SET doc_id=?, doc_hashes_json=?, updated_at=? WHERE id=?",
                (doc_id, _json_object(doc_hashes, "doc hashes"), utc_now(), node_id),
            ).rowcount
            if not updated:
                raise KeyError(f"unknown node: {node_id}")

    def node_by_doc_id(self, project_id: str, doc_id: str) -> dict[str, Any] | None:
        """The node ingested from the unit docs with this frontmatter id, if any."""
        row = self.conn.execute("SELECT id FROM nodes WHERE project_id=? AND doc_id=?", (project_id, doc_id)).fetchone()
        return self.get_node(row["id"]) if row else None

    def update_node_spec(self, node_id: str, spec_text: str) -> None:
        self._update_node_field(node_id, "spec_text", spec_text)

    def update_node_contract(self, node_id: str, contract: dict[str, Any]) -> None:
        self._update_node_field(node_id, "contract_json", _json_object(contract, "contract"))

    def update_node_settings(self, node_id: str, settings: dict[str, Any]) -> None:
        """Replace a node's per-node settings (application language/platform)."""
        self._update_node_field(node_id, "settings_json", _json_object(settings, "settings"))

    def _update_node_field(self, node_id: str, field: str, value: str) -> None:
        if field not in {"spec_text", "contract_json", "settings_json"}:
            raise ValueError("unsupported node field")
        with self._transaction() as conn:
            row = conn.execute("SELECT project_id FROM nodes WHERE id=?", (node_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown node: {node_id}")
            conn.execute(f"UPDATE nodes SET {field}=?, updated_at=? WHERE id=?", (value, utc_now(), node_id))
            self._recompute_project_hashes(conn, row["project_id"])
            self._insert_event(conn, row["project_id"], node_id=node_id, event_type="node.spec_changed" if field == "spec_text" else "node.contract_changed",
                               message="Node specification updated" if field == "spec_text" else "Node contract updated")
        self.refresh_unit_docs(node_id)

    def set_node_dependencies(self, node_id: str, depends_on: Sequence[str]) -> None:
        with self._transaction() as conn:
            row = conn.execute("SELECT project_id, parent_id FROM nodes WHERE id=?", (node_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown node: {node_id}")
            self._validate_dependencies(conn, row["project_id"], row["parent_id"], node_id, depends_on)
            conn.execute("DELETE FROM node_dependencies WHERE node_id=?", (node_id,))
            for ordinal, dependency_id in enumerate(depends_on):
                conn.execute(
                    "INSERT INTO node_dependencies(node_id, dependency_node_id, ordinal) VALUES (?, ?, ?)",
                    (node_id, dependency_id, ordinal),
                )
            self._recompute_project_hashes(conn, row["project_id"])
            self._insert_event(conn, row["project_id"], node_id=node_id, event_type="node.dependencies_changed",
                               message="Node dependencies updated", data={"depends_on": list(depends_on)})
        self.refresh_unit_docs(node_id)

    def set_node_test_command(self, node_id: str, test_command: str | None) -> None:
        """Set the node's verification command (the command is not part of STO-5's hash)."""
        with self._transaction() as conn:
            row = conn.execute("SELECT project_id FROM nodes WHERE id=?", (node_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown node: {node_id}")
            conn.execute("UPDATE nodes SET test_command=?, updated_at=? WHERE id=?", (test_command, utc_now(), node_id))
            self._insert_event(conn, row["project_id"], node_id=node_id, event_type="node.test_command_changed",
                               message="Node test command updated", data={"test_command": test_command})

    def increment_node_attempts(self, node_id: str, amount: int = 1) -> int:
        """Increment the persisted node attempt counter and return its new value."""
        amount = int(amount)
        if amount < 1:
            raise ValueError("attempt increment must be positive")
        with self._transaction() as conn:
            row = conn.execute("SELECT project_id, attempts FROM nodes WHERE id=?", (node_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown node: {node_id}")
            attempts = int(row["attempts"]) + amount
            conn.execute("UPDATE nodes SET attempts=?, updated_at=? WHERE id=?", (attempts, utc_now(), node_id))
            self._insert_event(conn, row["project_id"], node_id=node_id, event_type="node.attempts_updated",
                               message=f"Node attempt count is now {attempts}", data={"attempts": attempts})
            return attempts

    def _validate_dependencies(
        self,
        conn: sqlite3.Connection,
        project_id: str,
        parent_id: str | None,
        node_id: str,
        depends_on: Sequence[str],
    ) -> None:
        if len(set(depends_on)) != len(depends_on):
            raise DependencyError("dependency list contains duplicates")
        if node_id in depends_on:
            raise DependencyError("a node cannot depend on itself")
        for dependency_id in depends_on:
            row = conn.execute(
                "SELECT project_id, parent_id FROM nodes WHERE id=?", (dependency_id,)
            ).fetchone()
            if row is None:
                raise DependencyError(f"unknown dependency node: {dependency_id}")
            if row["project_id"] != project_id or row["parent_id"] != parent_id:
                raise DependencyError("depends_on entries must be siblings in the same project")

    # ------------------------------------------------------------------
    # Content hashing and stale propagation (STO-5)
    # ------------------------------------------------------------------
    def recompute_project_hashes(self, project_id: str) -> dict[str, str]:
        with self._transaction() as conn:
            return self._recompute_project_hashes(conn, project_id)

    def _hash_inputs(self, conn: sqlite3.Connection, project_id: str,
                     ) -> tuple[list[sqlite3.Row], dict[str, list[str]]]:
        rows = conn.execute("SELECT * FROM nodes WHERE project_id=?", (project_id,)).fetchall()
        if not rows:
            return rows, {}
        dep_map: dict[str, list[str]] = {}
        for row in rows:
            dep_map[row["id"]] = [r["dependency_node_id"] for r in conn.execute(
                "SELECT dependency_node_id FROM node_dependencies WHERE node_id=? ORDER BY ordinal", (row["id"],)
            ).fetchall()]
        return rows, dep_map

    def _content_hashes(self, rows: list[sqlite3.Row], dep_map: dict[str, list[str]],
                        overrides: dict[str, dict[str, Any]] | None = None) -> dict[str, str]:
        """STO-5 content hashes for a project's rows, without writing anything.

        *overrides* maps a node id to replacement ``spec_text`` and/or ``contract`` values, so a caller can
        ask what the hashes would be once a given spec or contract is stored (``nai docs impact``).
        """
        by_id = {row["id"]: row for row in rows}
        over: dict[str, dict[str, Any]] = overrides or {}

        def spec_of(node_id: str) -> str:
            return str(over.get(node_id, {}).get("spec_text", by_id[node_id]["spec_text"] or ""))

        def contract_of(node_id: str) -> Any:
            replacement = over.get(node_id, {})
            if "contract" in replacement:
                return replacement["contract"]
            return json.loads(by_id[node_id]["contract_json"] or "{}")

        hashes: dict[str, str] = {}
        visiting: set[str] = set()

        def calculate(node_id: str) -> str:
            if node_id in hashes:
                return hashes[node_id]
            if node_id in visiting:
                raise DependencyCycleError(f"dependency cycle includes node {node_id}")
            visiting.add(node_id)
            row = by_id[node_id]
            parent_contract = None
            parent_id = row["parent_id"]
            if parent_id:
                if parent_id not in by_id:
                    raise StoreError(f"node {node_id} has missing parent {parent_id}")
                parent_contract = contract_of(parent_id)
                # Calculate the parent first to guarantee a stable hierarchy traversal.
                calculate(parent_id)
            dependency_hashes = []
            for dependency_id in dep_map[node_id]:
                if dependency_id not in by_id:
                    raise DependencyError(f"node {node_id} references missing dependency {dependency_id}")
                calculate(dependency_id)  # cycle detection + update the dependency itself
                # Only the dependency's interface participates (amended §4).
                dependency_hashes.append(sha1_text(canonical_json(contract_of(dependency_id))))
            hashes[node_id] = content_hash(spec_of(node_id), contract_of(node_id), dependency_hashes,
                                           parent_contract)
            visiting.remove(node_id)
            return hashes[node_id]

        # Parent-first recursion plus dependency recursion handles arbitrary row order.
        for node_id in sorted(by_id):
            calculate(node_id)
        return hashes

    def project_hash_preview(self, project_id: str,
                             overrides: dict[str, dict[str, Any]]) -> dict[str, dict[str, str]]:
        """What ``recompute_project_hashes`` would change if *overrides* were written, writing nothing.

        Returns ``{node_id: {"old": ..., "new": ...}}`` for every node whose STO-5 content hash would change;
        nodes without a previous hash are left out. Read-only, so a report can be produced without touching
        the store's state or statuses.
        """
        rows, dep_map = self._hash_inputs(self.conn, project_id)
        if not rows:
            return {}
        hashes = self._content_hashes(rows, dep_map, overrides)
        old = {row["id"]: row["content_hash"] for row in rows}
        return {node_id: {"old": old[node_id] or "", "new": value}
                for node_id, value in sorted(hashes.items())
                if old[node_id] and old[node_id] != value}

    def _recompute_project_hashes(self, conn: sqlite3.Connection, project_id: str, *,
                                  overrides: dict[str, dict[str, Any]] | None = None,
                                  write: bool = True) -> dict[str, str]:
        rows, dep_map = self._hash_inputs(conn, project_id)
        by_id = {row["id"]: row for row in rows}
        if not rows:
            return {}
        hashes = self._content_hashes(rows, dep_map, overrides)
        if not write:
            return hashes
        for node_id in sorted(by_id):
            row, new_hash = by_id[node_id], hashes[node_id]
            old_hash = row["content_hash"]
            if old_hash == new_hash:
                continue
            conn.execute("UPDATE nodes SET content_hash=?, updated_at=? WHERE id=?", (new_hash, utc_now(), node_id))
            if old_hash is not None:
                self._mark_node_stale(conn, row, old_hash, new_hash)
                self._insert_event(
                    conn, project_id, node_id=node_id, event_type="node.content_hash_changed",
                    message=f"Content hash changed for node '{row['name']}'",
                    data={"old_hash": old_hash, "new_hash": new_hash},
                )
        return hashes

    def _mark_node_stale(self, conn: sqlite3.Connection, old_row: sqlite3.Row, old_hash: str, new_hash: str) -> None:
        if str(old_row["status"] or "") in HASH_DESIGN_STATUSES:
            return
        # Route hash invalidation through the same authoritative status transition
        # function used by scheduler/owner actions (STO-4).
        rejected = self._apply_node_status_transition(
            conn,
            old_row["id"],
            "stale",
            note="content hash changed",
            data={"old_hash": old_hash, "new_hash": new_hash},
        )
        if rejected:
            raise StoreError(rejected)

    # ------------------------------------------------------------------
    # Node status machine (STO-4)
    # ------------------------------------------------------------------
    def _apply_node_status_transition(
        self,
        conn: sqlite3.Connection,
        node_id: str,
        new_status: str,
        *,
        note: str = "",
        data: dict[str, Any] | None = None,
    ) -> str | None:
        """The single function that validates and applies every node transition.

        Returns a rejection message rather than raising so its caller can commit
        the required audit event before surfacing :class:`InvalidTransition`.
        """
        if new_status not in NODE_STATUSES:
            return f"Unknown node status: {new_status}"
        row = conn.execute("SELECT project_id, name, status, content_hash FROM nodes WHERE id=?", (node_id,)).fetchone()
        if row is None:
            raise KeyError(f"unknown node: {node_id}")
        old_status = row["status"]
        if new_status == old_status:
            return None
        if new_status not in _ALLOWED_TRANSITIONS[old_status]:
            message = f"Invalid node status transition: {old_status} -> {new_status}"
            self._insert_event(
                conn, row["project_id"], node_id=node_id, level="warning",
                event_type="node.transition_rejected", message=message,
                data={"from": old_status, "to": new_status, "note": note},
            )
            return message
        now = utc_now()
        if new_status == "done":
            conn.execute(
                "UPDATE nodes SET status=?, built_hash=content_hash, updated_at=? WHERE id=?",
                (new_status, now, node_id),
            )
        else:
            conn.execute("UPDATE nodes SET status=?, updated_at=? WHERE id=?", (new_status, now, node_id))
        event_data = {"from": old_status, "to": new_status}
        if note:
            event_data["note"] = note
        if data:
            event_data.update(data)
        self._insert_event(
            conn, row["project_id"], node_id=node_id,
            event_type="node.status_changed", message=f"Node '{row['name']}' status: {old_status} -> {new_status}",
            data=event_data,
        )
        return None

    def transition_node_status(
        self,
        node_id: str,
        new_status: str,
        *,
        note: str = "",
        data: dict[str, Any] | None = None,
    ) -> str:
        """Apply the authoritative node-status transition function.

        Rejected transitions are committed as warning events before the
        :class:`InvalidTransition` is raised, so the audit row survives.
        """
        if new_status not in NODE_STATUSES:
            raise ValueError(f"unknown node status: {new_status}")
        rejected = None
        with self._transaction() as conn:
            row = conn.execute("SELECT status FROM nodes WHERE id=?", (node_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown node: {node_id}")
            current = row["status"]
            rejected = self._apply_node_status_transition(conn, node_id, new_status, note=note, data=data)
        if rejected:
            raise InvalidTransition(rejected)
        return new_status if current != new_status else current

    # ------------------------------------------------------------------
    # Requirements and test records
    # ------------------------------------------------------------------
    def replace_requirements(self, node_id: str, requirements: Sequence[dict[str, Any]]) -> None:
        seen: set[str] = set()
        normalized = []
        for item in requirements:
            requirement_id = str(item["id"])
            if requirement_id in seen:
                raise ValueError(f"duplicate requirement id: {requirement_id}")
            seen.add(requirement_id)
            normalized.append((requirement_id, str(item["text"]), int(bool(item.get("testable", True)))))
        with self._transaction() as conn:
            row = conn.execute("SELECT project_id FROM nodes WHERE id=?", (node_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown node: {node_id}")
            conn.execute("DELETE FROM requirements WHERE node_id=?", (node_id,))
            conn.executemany(
                "INSERT INTO requirements(node_id, requirement_id, text, testable) VALUES (?, ?, ?, ?)",
                [(node_id, rid, text, testable) for rid, text, testable in normalized],
            )
            self._insert_event(conn, row["project_id"], node_id=node_id, event_type="node.requirements_updated",
                               message=f"Stored {len(normalized)} requirements")

    def list_requirements(self, node_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT requirement_id AS id, node_id, text, testable FROM requirements WHERE node_id=? ORDER BY requirement_id",
            (node_id,),
        ).fetchall()
        result = [dict(row) for row in rows]
        for item in result:
            item["testable"] = bool(item["testable"])
        return result

    def upsert_test_record(
        self,
        node_id: str,
        file_path: str,
        requirement_ids: Sequence[str],
        frozen_hash: str,
        *,
        last_result: str = "none",
        last_run_at: str | None = None,
    ) -> None:
        if last_result not in {"pass", "fail", "error", "none"}:
            raise ValueError(f"invalid test result: {last_result}")
        with self._transaction() as conn:
            conn.execute(
                """INSERT INTO test_records(node_id, file_path, requirement_ids_json, frozen_hash, last_result, last_run_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(node_id, file_path) DO UPDATE SET
                     requirement_ids_json=excluded.requirement_ids_json,
                     frozen_hash=excluded.frozen_hash,
                     last_result=excluded.last_result,
                     last_run_at=excluded.last_run_at""",
                (node_id, file_path, canonical_json(list(requirement_ids)), frozen_hash, last_result, last_run_at),
            )

    def list_test_records(self, node_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM test_records WHERE node_id=? ORDER BY file_path", (node_id,)).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            _decode_json(item, "requirement_ids_json", "requirement_ids")
            out.append(item)
        return out
