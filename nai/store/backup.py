"""Daily backups and project export/import (STO-7, STO-8)."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import layout, manifest, paths
from ._base import StoreBase
from ._common import (
    LEGACY_NODE_KINDS,
    _restore_project_tree,
    _safe_relative_path,
    _tree_parts,
    _validated_import_settings,
    canonical_json,
    new_id,
    utc_now,
)
from .errors import ExportImportError, StoreError


class BackupMixin(StoreBase):
    """Daily snapshots plus project export, import and bundle reading."""

    if TYPE_CHECKING:
        # Provided by ProjectsMixin.
        def get_project(self, project_id: str) -> dict[str, Any] | None: ...

    # ------------------------------------------------------------------
    # Backups (STO-8)
    # ------------------------------------------------------------------
    def backup_now(self, *, today: str | None = None) -> Path:
        if self.read_only:
            raise StoreError("cannot create backup from a read-only store")
        if not self.backup_dir:
            raise StoreError("backup_dir was not configured")
        day = today or datetime.now(timezone.utc).strftime("%Y%m%d")
        if not re.fullmatch(r"\d{8}", day):
            raise ValueError("today must be YYYYMMDD")
        with self._backup_lock:
            return self._write_backup(day)

    def backup_if_due(self, *, today: str | None = None) -> Path | None:
        if self.read_only or not self.backup_dir:
            return None
        day = today or datetime.now(timezone.utc).strftime("%Y%m%d")
        if not re.fullmatch(r"\d{8}", day):
            raise ValueError("today must be YYYYMMDD")
        with self._backup_lock:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            daily = self.backup_dir / f"nai-{day}.sqlite3"
            if daily.exists():
                metadata_path = Path(str(daily) + ".meta.json")
                try:
                    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                    previous_signature = metadata.get("source_signature")
                except (OSError, ValueError, AttributeError):
                    previous_signature = None
                if previous_signature == self._database_signature():
                    self._prune_backups()
                    return None
                # Refresh today's snapshot after writes so a startup backup does
                # not remain an empty/pre-change copy for the rest of the day.
                return self._write_backup(day, replace_daily=True)
            return self._write_backup(day)

    def _database_signature(self) -> dict[str, dict[str, int] | None]:
        signature: dict[str, dict[str, int] | None] = {}
        for label, path in (("database", self.db_path), ("wal", Path(str(self.db_path) + "-wal"))):
            try:
                stat = path.stat()
                signature[label] = {"mtime_ns": stat.st_mtime_ns, "size": stat.st_size}
            except FileNotFoundError:
                signature[label] = None
        return signature

    def _write_backup(self, day: str, *, replace_daily: bool = False) -> Path:
        assert self.backup_dir is not None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        daily = self.backup_dir / f"nai-{day}.sqlite3"
        if replace_daily and daily.exists():
            destination = self.backup_dir / f".{daily.name}.{new_id()}.tmp"
        elif daily.exists():
            destination = self.backup_dir / f"nai-{day}-{datetime.now(timezone.utc).strftime('%H%M%S%f')}.sqlite3"
        else:
            destination = daily
        source = sqlite3.connect(self.db_path, timeout=10)
        target = sqlite3.connect(destination)
        try:
            source.backup(target)
            target.commit()
        except Exception:
            target.close()
            source.close()
            destination.unlink(missing_ok=True)
            raise
        else:
            target.close()
            source.close()
        if replace_daily:
            destination.replace(daily)
            destination = daily
        if destination == daily:
            metadata_path = Path(str(daily) + ".meta.json")
            temporary_metadata = metadata_path.with_name(metadata_path.name + ".tmp")
            temporary_metadata.write_text(
                canonical_json({"source_signature": self._database_signature()}) + "\n",
                encoding="utf-8",
            )
            temporary_metadata.replace(metadata_path)
        self._prune_backups()
        self.last_backup_error = None
        return destination

    def _prune_backups(self) -> None:
        if not self.backup_dir:
            return
        backups = sorted(self.backup_dir.glob("nai-*.sqlite3"), key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
        for path in backups[self.backup_keep:]:
            path.unlink(missing_ok=True)
            Path(str(path) + ".meta.json").unlink(missing_ok=True)

    # ------------------------------------------------------------------
    # Project export/import (STO-7)
    # ------------------------------------------------------------------
    def _bundle_tables(self, project_id: str) -> dict[str, list[dict[str, Any]]]:
        project = self.conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if project is None:
            raise KeyError(f"unknown project: {project_id}")
        nodes = [dict(r) for r in self.conn.execute("SELECT * FROM nodes WHERE project_id=? ORDER BY created_at, id", (project_id,)).fetchall()]
        node_ids = [r["id"] for r in nodes]
        def in_nodes(table: str, column: str = "node_id") -> list[dict[str, Any]]:
            if not node_ids:
                return []
            marks = ",".join("?" for _ in node_ids)
            return [dict(r) for r in self.conn.execute(f"SELECT * FROM {table} WHERE {column} IN ({marks})", node_ids).fetchall()]
        jobs = [dict(r) for r in self.conn.execute("SELECT * FROM jobs WHERE project_id=? ORDER BY created_at, id", (project_id,)).fetchall()]
        events = [dict(r) for r in self.conn.execute("SELECT * FROM events WHERE project_id=? ORDER BY time, id", (project_id,)).fetchall()]
        artifacts = [dict(r) for r in self.conn.execute("SELECT * FROM artifacts WHERE project_id=? ORDER BY created_at, id", (project_id,)).fetchall()]
        commands = [dict(r) for r in self.conn.execute(
            "SELECT * FROM commands WHERE project_id=? AND status IN ('succeeded','failed','cancelled') ORDER BY created_at, id", (project_id,)
        ).fetchall()]
        # Keep only event/job/node links belonging to the exported project.
        dependencies = []
        if node_ids:
            marks = ",".join("?" for _ in node_ids)
            dependencies = [dict(r) for r in self.conn.execute(
                f"SELECT * FROM node_dependencies WHERE node_id IN ({marks}) ORDER BY node_id, ordinal", node_ids
            ).fetchall()]
        return {
            "projects": [dict(project)],
            "nodes": nodes,
            "node_dependencies": dependencies,
            "requirements": in_nodes("requirements"),
            "test_records": in_nodes("test_records"),
            "jobs": jobs,
            "events": events,
            "artifacts": artifacts,
            "approvals": in_nodes("approvals"),
            "commands": commands,
        }

    def export_project(self, project_id: str, destination: str | Path) -> Path:
        """Export one project to a directory or `.zip` archive."""
        destination = Path(destination).expanduser().resolve()
        project = self.get_project(project_id)
        if project is None:
            raise KeyError(f"unknown project: {project_id}")
        tables = self._bundle_tables(project_id)
        artifact_files: dict[str, str] = {}
        workspace = Path(project["workspace_path"]).resolve()
        is_zip = destination.suffix.lower() == ".zip"
        destination.parent.mkdir(parents=True, exist_ok=True)
        stage: Path | None = Path(tempfile.mkdtemp(prefix="nai-export-", dir=destination.parent))
        try:
            assert stage is not None
            artifact_dir = stage / "artifacts"
            artifact_dir.mkdir()
            for artifact in tables["artifacts"]:
                relative = _safe_relative_path(artifact["path"])
                source = (workspace / relative).resolve()
                if workspace != source and workspace not in source.parents:
                    raise ExportImportError(f"artifact escapes workspace: {artifact['path']}")
                if not source.is_file():
                    raise ExportImportError(f"artifact file missing: {artifact['path']}")
                data = source.read_bytes()
                if hashlib.sha1(data).hexdigest() != artifact["sha1"]:
                    raise ExportImportError(f"artifact hash mismatch: {artifact['path']}")
                bundle_name = f"artifacts/{artifact['id']}.bin"
                (stage / bundle_name).write_bytes(data)
                artifact_files[artifact["id"]] = bundle_name
            tree_files: list[dict[str, Any]] = []
            for relpath, entry in sorted(manifest.read(workspace).items()):
                parts = _tree_parts(relpath)
                if parts is None:
                    continue
                try:
                    source = paths.resolve_relative(workspace, relpath)
                except (ValueError, OSError):
                    continue
                if not source.is_file():
                    continue
                data = source.read_bytes()
                target = stage / "tree" / Path(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                tree_files.append({
                    "path": relpath,
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "node_id": entry.get("node_id"),
                    "stage": entry.get("stage"),
                })
            bundle_manifest = {
                "format": "nai-project-export",
                "format_version": 1,
                "exported_at": utc_now(),
                "project_id": project_id,
                "tables": tables,
                "artifact_files": artifact_files,
                "tree_files": tree_files,
            }
            (stage / "manifest.json").write_text(canonical_json(bundle_manifest) + "\n", encoding="utf-8")
            if is_zip:
                temp_zip = destination.with_name(destination.name + ".tmp")
                with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                    for path in sorted(stage.rglob("*")):
                        if path.is_file():
                            archive.write(path, path.relative_to(stage).as_posix())
                temp_zip.replace(destination)
            else:
                if destination.exists():
                    if not destination.is_dir() or any(destination.iterdir()):
                        raise FileExistsError(f"export destination exists and is not empty: {destination}")
                    destination.rmdir()
                stage.replace(destination)
                stage = None  # staged directory was moved
            return destination
        finally:
            if stage is not None and stage.exists() and stage.is_dir():
                shutil.rmtree(stage, ignore_errors=True)

    def import_project(
        self,
        source: str | Path,
        *,
        workspace_path: str | Path | None = None,
        project_id: str | None = None,
    ) -> str:
        """Import a directory or zip project bundle, remapping all primary ids."""
        if self.read_only:
            raise StoreError("cannot import into a read-only store")
        source = Path(source).expanduser().resolve()
        with _BundleReader(source) as bundle:
            try:
                bundle_manifest = json.loads(bundle.read("manifest.json").decode("utf-8"))
            except Exception as exc:
                raise ExportImportError(f"cannot read manifest: {exc}") from exc
            if bundle_manifest.get("format") != "nai-project-export" or bundle_manifest.get("format_version") != 1:
                raise ExportImportError("unsupported project export format/version")
            tables = bundle_manifest.get("tables")
            if not isinstance(tables, dict) or not isinstance(tables.get("projects"), list) or len(tables["projects"]) != 1:
                raise ExportImportError("manifest must contain exactly one project")
            original_project = tables["projects"][0]
            old_project_id = original_project["id"]
            original_project["settings_json"] = canonical_json(
                _validated_import_settings(original_project.get("settings_json"))
            )
            new_project_id = project_id or new_id()
            if self.conn.execute("SELECT 1 FROM projects WHERE id=?", (new_project_id,)).fetchone():
                raise ExportImportError(f"project id already exists: {new_project_id}")
            if workspace_path is None:
                output_root = paths.validate_output_root(
                    original_project.get("output_root") or paths.default_output_root(self.db_path)
                )
                existing = {row["slug"] for row in self.conn.execute(
                    "SELECT slug FROM projects WHERE output_root=?", (str(output_root),)
                ).fetchall() if row["slug"]}
                slug = layout.unique_slug(
                    str(original_project.get("slug") or original_project.get("name") or "project"), existing,
                )
                workspace = layout.project_root(output_root, slug)
            else:
                workspace = Path(workspace_path).expanduser().resolve()
                output_root = workspace.parent
                existing = {row["slug"] for row in self.conn.execute(
                    "SELECT slug FROM projects WHERE output_root=?", (str(output_root),)
                ).fetchall() if row["slug"]}
                slug = layout.unique_slug(workspace.name, existing)
            workspace_existed = workspace.exists()
            workspace.mkdir(parents=True, exist_ok=True)
            if paths.read_marker(workspace) is None:
                paths.write_marker(workspace, project_id=new_project_id, slug=slug,
                                   name=str(original_project.get("name") or ""))
            if not layout.manifest_path(workspace).is_file():
                manifest.write(workspace, {})

            # Generate new globally unique IDs for every primary-keyed project row.
            id_maps: dict[str, dict[str, str]] = {}
            for table in ("nodes", "jobs", "events", "artifacts", "approvals", "commands"):
                id_maps[table] = {row["id"]: new_id() for row in tables.get(table, [])}
            id_maps["projects"] = {old_project_id: new_project_id}
            node_slugs: dict[str, str] = {}

            try:
                with self._transaction() as conn:
                    p = dict(original_project)
                    p.update(id=new_project_id, workspace_path=str(workspace), slug=slug,
                             output_root=str(output_root))
                    conn.execute(
                        "INSERT INTO projects(id,name,brief,workspace_path,slug,output_root,status,created_at,settings_json) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        tuple(p[k] for k in ("id", "name", "brief", "workspace_path", "slug", "output_root",
                                             "status", "created_at", "settings_json")),
                    )
                    sibling_slugs: dict[str | None, set[str]] = {}
                    for row in tables.get("nodes", []):
                        parent = row.get("parent_id")
                        taken = sibling_slugs.setdefault(parent, set())
                        node_slug = row.get("slug") or layout.unique_slug(str(row["name"]), taken)
                        taken.add(str(node_slug))
                        node_slugs[row["id"]] = str(node_slug)
                        conn.execute(
                            """INSERT INTO nodes(id,project_id,parent_id,kind,name,objective,spec_text,contract_json,status,
                               content_hash,built_hash,attempts,test_command,slug,created_at,updated_at)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (id_maps["nodes"][row["id"]], new_project_id,
                             id_maps["nodes"].get(row.get("parent_id")) if row.get("parent_id") else None,
                             LEGACY_NODE_KINDS.get(row["kind"], row["kind"]), row["name"], row["objective"], row["spec_text"], row["contract_json"], row["status"],
                             row.get("content_hash"), row.get("built_hash"), row["attempts"], row.get("test_command"),
                             node_slug, row["created_at"], row["updated_at"]),
                        )
                    for row in tables.get("node_dependencies", []):
                        conn.execute(
                            "INSERT INTO node_dependencies(node_id,dependency_node_id,ordinal) VALUES (?,?,?)",
                            (id_maps["nodes"][row["node_id"]], id_maps["nodes"][row["dependency_node_id"]], row["ordinal"]),
                        )
                    for row in tables.get("requirements", []):
                        conn.execute(
                            "INSERT INTO requirements(node_id,requirement_id,text,testable) VALUES (?,?,?,?)",
                            (id_maps["nodes"][row["node_id"]], row["requirement_id"], row["text"], row["testable"]),
                        )
                    for row in tables.get("test_records", []):
                        conn.execute(
                            "INSERT INTO test_records(node_id,file_path,requirement_ids_json,frozen_hash,last_result,last_run_at) VALUES (?,?,?,?,?,?)",
                            (id_maps["nodes"][row["node_id"]], row["file_path"], row["requirement_ids_json"], row["frozen_hash"], row["last_result"], row.get("last_run_at")),
                        )
                    for row in tables.get("jobs", []):
                        conn.execute(
                            """INSERT INTO jobs(id,project_id,node_id,kind,model_role,status,attempt,input_ref_json,result_ref_json,
                               tokens_in,tokens_out,started_at,ended_at,error,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (id_maps["jobs"][row["id"]], new_project_id,
                             id_maps["nodes"].get(row.get("node_id")) if row.get("node_id") else None,
                             row["kind"], row["model_role"], row["status"], row["attempt"], row["input_ref_json"], row["result_ref_json"],
                             row.get("tokens_in"), row.get("tokens_out"), row.get("started_at"), row.get("ended_at"), row.get("error"), row["created_at"]),
                        )
                    for row in tables.get("events", []):
                        conn.execute(
                            "INSERT INTO events(id,project_id,node_id,job_id,time,level,type,message,data_json) VALUES (?,?,?,?,?,?,?,?,?)",
                            (id_maps["events"][row["id"]], new_project_id,
                             id_maps["nodes"].get(row.get("node_id")) if row.get("node_id") else None,
                             id_maps["jobs"].get(row.get("job_id")) if row.get("job_id") else None,
                             row["time"], row["level"], row["type"], row["message"], row["data_json"]),
                        )
                    for row in tables.get("artifacts", []):
                        bundle_name = bundle_manifest.get("artifact_files", {}).get(row["id"])
                        if not bundle_name:
                            raise ExportImportError(f"artifact file mapping missing for {row['id']}")
                        bundle_relative = _safe_relative_path(bundle_name).as_posix()
                        data = bundle.read(bundle_relative)
                        if hashlib.sha1(data).hexdigest() != row["sha1"]:
                            raise ExportImportError(f"artifact hash mismatch for {row['path']}")
                        relative = _safe_relative_path(row["path"])
                        if not relative.parts[:2] == (".nai", "artifacts"):
                            raise ExportImportError(f"artifact is outside .nai/artifacts: {row['path']}")
                        target = (workspace / relative).resolve()
                        if workspace != target and workspace not in target.parents:
                            raise ExportImportError(f"artifact escapes target workspace: {row['path']}")
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(data)
                        conn.execute(
                            "INSERT INTO artifacts(id,project_id,node_id,kind,path,sha1,created_at) VALUES (?,?,?,?,?,?,?)",
                            (id_maps["artifacts"][row["id"]], new_project_id,
                             id_maps["nodes"].get(row.get("node_id")) if row.get("node_id") else None,
                             row["kind"], row["path"], row["sha1"], row["created_at"]),
                        )
                    for row in tables.get("approvals", []):
                        conn.execute(
                            "INSERT INTO approvals(id,node_id,stage,decision,note,time) VALUES (?,?,?,?,?,?)",
                            (id_maps["approvals"][row["id"]], id_maps["nodes"][row["node_id"]], row["stage"], row["decision"], row["note"], row["time"]),
                        )
                    for row in tables.get("commands", []):
                        conn.execute(
                            "INSERT INTO commands(id,project_id,node_id,action,payload_json,status,created_at,claimed_at,completed_at,error) VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (id_maps["commands"][row["id"]], new_project_id,
                             id_maps["nodes"].get(row.get("node_id")) if row.get("node_id") else None,
                             row["action"], row["payload_json"], row["status"], row["created_at"], row.get("claimed_at"), row.get("completed_at"), row.get("error")),
                        )
                    self._insert_event(conn, new_project_id, event_type="project.imported", message="Project imported from export bundle",
                                       data={"source_project_id": old_project_id})
                    _restore_project_tree(workspace, tables, id_maps, node_slugs, bundle_manifest, bundle)
            except Exception:
                if not workspace_existed:
                    shutil.rmtree(workspace, ignore_errors=True)
                raise
            for node in self.list_all_nodes(new_project_id):
                self.refresh_unit_docs(node["id"])
            return new_project_id


class _BundleReader:
    """Read files from an export directory or zip without extracting untrusted paths."""

    def __init__(self, source: Path) -> None:
        self.source = source
        self.archive: zipfile.ZipFile | None = None

    def __enter__(self) -> _BundleReader:
        if self.source.is_dir():
            self.archive = None
        elif self.source.is_file() and zipfile.is_zipfile(self.source):
            self.archive = zipfile.ZipFile(self.source, "r")
        else:
            raise ExportImportError(f"not a project export directory or zip: {self.source}")
        return self

    def read(self, name: str) -> bytes:
        relative = _safe_relative_path(name).as_posix()
        if self.archive:
            try:
                info = self.archive.getinfo(relative)
            except KeyError as exc:
                raise ExportImportError(f"bundle member missing: {relative}") from exc
            if info.is_dir():
                raise ExportImportError(f"bundle member is a directory: {relative}")
            return self.archive.read(info)
        root = self.source.resolve()
        path = (root / relative).resolve()
        if root != path and root not in path.parents:
            raise ExportImportError(f"bundle path escapes source directory: {relative}")
        if not path.is_file():
            raise ExportImportError(f"bundle member missing: {relative}")
        return path.read_bytes()

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.archive:
            self.archive.close()
