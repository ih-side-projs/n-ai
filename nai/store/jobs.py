"""Jobs, event listings and the command inbox (STO-3)."""
from __future__ import annotations

import sqlite3
from typing import Any

from ._base import StoreBase
from ._common import COMMAND_ACTIONS, JOB_KINDS, _decode_json, _json_object, new_id, utc_now


class JobsMixin(StoreBase):
    """Jobs, append-only event listing and the control-command inbox."""

    def list_events(
        self, project_id: str, *, node_id: str | None = None, limit: int = 500
    ) -> list[dict[str, Any]]:
        """Return the most recent `limit` events, in chronological order.

        Newest-first selection matters on long projects: callers restoring pause
        state or budget bases must see recent events, not the oldest ones.
        """
        if node_id:
            rows = self.conn.execute(
                "SELECT * FROM (SELECT * FROM events WHERE project_id=? AND node_id=? "
                "ORDER BY time DESC, id DESC LIMIT ?) ORDER BY time, id",
                (project_id, node_id, int(limit)),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM (SELECT * FROM events WHERE project_id=? "
                "ORDER BY time DESC, id DESC LIMIT ?) ORDER BY time, id",
                (project_id, int(limit)),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            _decode_json(item, "data_json", "data")
            result.append(item)
        return result

    # ------------------------------------------------------------------
    # Jobs
    # ------------------------------------------------------------------
    def create_job(
        self,
        project_id: str,
        kind: str,
        model_role: str,
        *,
        node_id: str | None = None,
        attempt: int = 1,
        input_ref: dict[str, Any] | None = None,
        job_id: str | None = None,
    ) -> str:
        if kind not in JOB_KINDS:
            raise ValueError(f"invalid job kind: {kind}")
        if model_role not in {"reasoner", "coder"}:
            raise ValueError(f"invalid model role: {model_role}")
        job_id = job_id or new_id()
        with self._transaction() as conn:
            conn.execute(
                """INSERT INTO jobs(id, project_id, node_id, kind, model_role, status, attempt,
                       input_ref_json, result_ref_json, created_at)
                   VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, '{}', ?)""",
                (job_id, project_id, node_id, kind, model_role, int(attempt), _json_object(input_ref if input_ref is not None else {}, "input_ref"), utc_now()),
            )
            self._insert_event(conn, project_id, node_id=node_id, job_id=job_id,
                               event_type="job.queued", message=f"Queued {kind} job for {model_role}")
        return job_id

    def update_job(self, job_id: str, **changes: Any) -> None:
        allowed = {"status", "attempt", "result_ref", "input_ref", "tokens_in", "tokens_out", "started_at", "ended_at", "error"}
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"unsupported job fields: {', '.join(sorted(unknown))}")
        if not changes:
            return
        values = dict(changes)
        if "result_ref" in values:
            values["result_ref_json"] = _json_object(values.pop("result_ref"), "result_ref")
        if "input_ref" in values:
            values["input_ref_json"] = _json_object(values.pop("input_ref"), "input_ref")
        if "status" in values and values["status"] not in {"queued", "running", "succeeded", "failed", "cancelled"}:
            raise ValueError(f"invalid job status: {values['status']}")
        with self._transaction() as conn:
            row = conn.execute("SELECT project_id, node_id FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown job: {job_id}")
            assignments = ", ".join(f"{field}=?" for field in values)
            conn.execute(f"UPDATE jobs SET {assignments} WHERE id=?", (*values.values(), job_id))
            self._insert_event(conn, row["project_id"], node_id=row["node_id"], job_id=job_id,
                               event_type="job.updated", message="Job updated", data={k: v for k, v in changes.items() if k != "result_ref"})

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            return None
        item = dict(row)
        _decode_json(item, "input_ref_json", "input_ref")
        _decode_json(item, "result_ref_json", "result_ref")
        return item

    def list_jobs(
        self,
        project_id: str,
        *,
        status: str | None = None,
        model_role: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        """Return the most recent `limit` matching jobs, in chronological order."""
        clauses, args = ["project_id=?"], [project_id]
        if status:
            clauses.append("status=?")
            args.append(status)
        if model_role:
            clauses.append("model_role=?")
            args.append(model_role)
        args.append(int(limit))
        rows = self.conn.execute(
            f"SELECT * FROM (SELECT * FROM jobs WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at DESC, id DESC LIMIT ?) ORDER BY created_at, id", args
        ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            _decode_json(item, "input_ref_json", "input_ref")
            _decode_json(item, "result_ref_json", "result_ref")
            out.append(item)
        return out

    # ------------------------------------------------------------------
    # Commands inbox (STO-3)
    # ------------------------------------------------------------------
    def enqueue_command(
        self,
        project_id: str,
        action: str,
        *,
        node_id: str | None = None,
        payload: dict[str, Any] | None = None,
        command_id: str | None = None,
    ) -> str:
        """Append a control command; valid on the read-only web query facade.

        When this Store was opened read-only, the command is inserted using a
        temporary connection. No other write operation is permitted on that
        facade; the runner remains responsible for processing the queue.
        """
        if action not in COMMAND_ACTIONS:
            raise ValueError(f"invalid command action: {action}")
        command_id = command_id or new_id()
        timestamp = utc_now()
        args = (command_id, project_id, node_id, action, _json_object(payload if payload is not None else {}, "command payload"), timestamp)
        if self.read_only:
            conn = sqlite3.connect(self.db_path, isolation_level=None, timeout=10)
            try:
                conn.execute("PRAGMA foreign_keys = ON")
                conn.execute("PRAGMA busy_timeout = 10000")
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "INSERT INTO commands(id, project_id, node_id, action, payload_json, status, created_at) VALUES (?, ?, ?, ?, ?, 'queued', ?)",
                    args,
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            with self._transaction() as conn:
                conn.execute(
                    "INSERT INTO commands(id, project_id, node_id, action, payload_json, status, created_at) VALUES (?, ?, ?, ?, ?, 'queued', ?)",
                    args,
                )
        return command_id

    def claim_commands(self, *, limit: int = 20) -> list[dict[str, Any]]:
        """Claim queued commands for the single runner/writer process."""
        now = utc_now()
        with self._transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM commands WHERE status='queued' ORDER BY created_at, id LIMIT ?", (int(limit),)
            ).fetchall()
            ids = [row["id"] for row in rows]
            if ids:
                conn.executemany("UPDATE commands SET status='running', claimed_at=? WHERE id=?", [(now, cid) for cid in ids])
            result = []
            for row in rows:
                item = dict(row)
                _decode_json(item, "payload_json", "payload")
                item["status"] = "running"
                item["claimed_at"] = now
                result.append(item)
            return result

    def complete_command(self, command_id: str, *, error: str | None = None) -> None:
        status = "failed" if error else "succeeded"
        with self._transaction() as conn:
            row = conn.execute("SELECT project_id, node_id FROM commands WHERE id=?", (command_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown command: {command_id}")
            conn.execute(
                "UPDATE commands SET status=?, completed_at=?, error=? WHERE id=?",
                (status, utc_now(), error, command_id),
            )
            self._insert_event(conn, row["project_id"], node_id=row["node_id"], event_type="command.completed",
                               level="error" if error else "info", message=f"Command {status}",
                               data={"command_id": command_id, "error": error})

    def list_commands(self, project_id: str, *, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            rows = self.conn.execute("SELECT * FROM commands WHERE project_id=? AND status=? ORDER BY created_at, id", (project_id, status)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM commands WHERE project_id=? ORDER BY created_at, id", (project_id,)).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            _decode_json(item, "payload_json", "payload")
            out.append(item)
        return out
