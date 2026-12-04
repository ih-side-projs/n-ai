"""Artifacts, approvals, model profiles and tool definitions."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ._base import StoreBase
from ._common import (
    APPROVAL_STAGES,
    ARTIFACT_KINDS,
    _decode_json,
    _json_object,
    _safe_filename,
    new_id,
    utc_now,
)
from .errors import StoreError


class ArtifactsMixin(StoreBase):
    """Artifacts, approvals, model profiles and tool definitions."""

    if TYPE_CHECKING:
        # Provided by ProjectsMixin.
        def get_project(self, project_id: str) -> dict[str, Any] | None: ...

    # ------------------------------------------------------------------
    # Artifacts and approvals
    # ------------------------------------------------------------------
    def add_artifact(
        self,
        project_id: str,
        kind: str,
        content: str | bytes,
        *,
        node_id: str | None = None,
        filename: str = "artifact.txt",
    ) -> str:
        if kind not in ARTIFACT_KINDS:
            raise ValueError(f"invalid artifact kind: {kind}")
        project = self.get_project(project_id)
        if project is None:
            raise KeyError(f"unknown project: {project_id}")
        if node_id is not None:
            node = self.conn.execute("SELECT project_id FROM nodes WHERE id=?", (node_id,)).fetchone()
            if node is None or node["project_id"] != project_id:
                raise ValueError("artifact node_id must belong to the specified project")
        artifact_id = new_id()
        data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        relative = Path(".nai") / "artifacts" / _safe_filename(node_id or "project") / f"{artifact_id}-{_safe_filename(filename)}"
        workspace = Path(project["workspace_path"]).resolve()
        destination = (workspace / relative).resolve()
        if workspace != destination and workspace not in destination.parents:
            raise StoreError("artifact path escapes project workspace")
        destination.parent.mkdir(parents=True, exist_ok=True)
        tmp = destination.with_suffix(destination.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(destination)
        digest = hashlib.sha1(data).hexdigest()
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO artifacts(id, project_id, node_id, kind, path, sha1, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (artifact_id, project_id, node_id, kind, relative.as_posix(), digest, utc_now()),
            )
            self._insert_event(conn, project_id, node_id=node_id, event_type="artifact.created",
                               message=f"Stored {kind} artifact ({len(data)} bytes)", data={"artifact_id": artifact_id, "path": relative.as_posix(), "sha1": digest})
        return artifact_id

    def list_artifacts(self, project_id: str, *, node_id: str | None = None) -> list[dict[str, Any]]:
        if node_id:
            rows = self.conn.execute("SELECT * FROM artifacts WHERE project_id=? AND node_id=? ORDER BY created_at, id", (project_id, node_id)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM artifacts WHERE project_id=? ORDER BY created_at, id", (project_id,)).fetchall()
        return [dict(row) for row in rows]

    def add_approval(
        self,
        node_id: str,
        stage: str,
        decision: str,
        *,
        note: str = "",
        approval_id: str | None = None,
        doc_hash: str = "",
        doc_text: str = "",
    ) -> str:
        """Record an approval. ``doc_hash``/``doc_text`` identify the unit-doc version that was reviewed."""
        if stage not in APPROVAL_STAGES:
            raise ValueError(f"invalid approval stage: {stage}")
        if decision not in {"approved", "rejected", "edited"}:
            raise ValueError(f"invalid approval decision: {decision}")
        approval_id = approval_id or new_id()
        with self._transaction() as conn:
            row = conn.execute("SELECT project_id FROM nodes WHERE id=?", (node_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown node: {node_id}")
            timestamp = utc_now()
            if self._has_column("approvals", "doc_hash"):
                conn.execute(
                    "INSERT INTO approvals(id, node_id, stage, decision, note, time, doc_hash, doc_text)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (approval_id, node_id, stage, decision, note, timestamp, str(doc_hash), str(doc_text)),
                )
            else:
                conn.execute(
                    "INSERT INTO approvals(id, node_id, stage, decision, note, time) VALUES (?, ?, ?, ?, ?, ?)",
                    (approval_id, node_id, stage, decision, note, timestamp),
                )
            self._insert_event(conn, row["project_id"], node_id=node_id, event_type="approval.recorded",
                               message=f"{stage} approval {decision}", data={"approval_id": approval_id, "stage": stage, "decision": decision, "note": note,
                                     "doc_hash": doc_hash}, time=timestamp)
        return approval_id

    def list_approvals(self, node_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM approvals WHERE node_id=? ORDER BY time, id", (node_id,)).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Model profiles and tool definitions
    # ------------------------------------------------------------------
    def save_model_profile(
        self,
        name: str,
        reasoner: dict[str, Any],
        coder: dict[str, Any],
        *,
        swap_cost_seconds: float | None = None,
    ) -> None:
        if swap_cost_seconds is not None and swap_cost_seconds < 0:
            raise ValueError("swap_cost_seconds cannot be negative")
        with self._transaction() as conn:
            conn.execute(
                """INSERT INTO model_profiles(name, reasoner_json, coder_json, swap_cost_seconds)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(name) DO UPDATE SET reasoner_json=excluded.reasoner_json,
                     coder_json=excluded.coder_json, swap_cost_seconds=excluded.swap_cost_seconds""",
                (name, _json_object(reasoner, "reasoner profile"), _json_object(coder, "coder profile"), swap_cost_seconds),
            )

    def get_model_profile(self, name: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM model_profiles WHERE name=?", (name,)).fetchone()
        if row is None:
            return None
        item = dict(row)
        _decode_json(item, "reasoner_json", "reasoner")
        _decode_json(item, "coder_json", "coder")
        return item

    def register_tool_def(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        family: str,
        side_effects: str,
        timeout_seconds: int,
    ) -> None:
        if side_effects not in {"none", "writes-outputs"}:
            raise ValueError(f"invalid tool side effects: {side_effects}")
        if int(timeout_seconds) <= 0:
            raise ValueError("timeout_seconds must be positive")
        with self._transaction() as conn:
            conn.execute(
                """INSERT INTO tool_defs(name, description, parameters_json, family, side_effects, timeout_seconds)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(name) DO UPDATE SET description=excluded.description,
                     parameters_json=excluded.parameters_json, family=excluded.family,
                     side_effects=excluded.side_effects, timeout_seconds=excluded.timeout_seconds""",
                (name, description, _json_object(parameters, "tool parameters"), family, side_effects, int(timeout_seconds)),
            )

    def list_tool_defs(self, *, family: str | None = None) -> list[dict[str, Any]]:
        if family:
            rows = self.conn.execute("SELECT * FROM tool_defs WHERE family=? ORDER BY name", (family,)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM tool_defs ORDER BY name").fetchall()
        out = []
        for row in rows:
            item = dict(row)
            _decode_json(item, "parameters_json", "parameters")
            out.append(item)
        return out
