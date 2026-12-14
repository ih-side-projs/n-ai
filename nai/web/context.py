"""Shared request-time context for the N-AI web dashboard."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request
from fastapi.templating import Jinja2Templates

from nai.store import Store

from ..workflow import next_step, project_phase_summary
from .helpers import WebSettings, _tool_rows, _worker_rows
from .metrics import _all_nodes
from .models import ModelServerClient


@dataclass
class AppContext:
    settings: WebSettings
    templates: Jinja2Templates
    model_client: ModelServerClient
    open_store: Any
    get_store: Any
    render: Any
    project_or_404: Any
    node_or_404: Any
    runner_status: Any
    project_tree: Any
    project_summary: Any
    node_page_data: Any
    tool_rows: Any
    worker_rows: Any
    service_call: Any
    save_intake_answers: Any
    enqueue_command: Any
    writable_store: Any
    read_store: Any


def build_app_context(settings: WebSettings, templates: Jinja2Templates,
                      model_client: ModelServerClient) -> AppContext:
    def open_store() -> Store:
        if not settings.database_path.is_file():
            raise HTTPException(status_code=503, detail=f"N-AI database not found: {settings.database_path}. Start the store/runner or initialize the database first.")
        try:
            return Store(settings.database_path, read_only=True)
        except (OSError, sqlite3.Error, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail=f"Could not open N-AI database read-only: {exc}") from exc

    def get_store() -> Generator[Store, None, None]:
        store = open_store()
        try:
            yield store
        finally:
            store.close()

    def render(request: Request, name: str, context: dict[str, Any] | None = None, status_code: int = 200):
        payload = {"request": request, "csrf_token": request.state.csrf_token, **(context or {})}
        response = templates.TemplateResponse(request=request, name=name, context=payload, status_code=status_code)
        # Control pages reflect live store state; never let a browser cache or
        # bfcache silently show an old filter/view after a command is processed.
        response.headers["Cache-Control"] = "no-store"
        return response

    def project_or_404(store: Store, project_id: str) -> dict[str, Any]:
        project = store.get_project(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return project

    def node_or_404(store: Store, project_id: str, node_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        project = project_or_404(store, project_id)
        node = store.get_node(node_id)
        if node is None or node["project_id"] != project_id:
            raise HTTPException(status_code=404, detail="Node not found")
        return project, node

    def runner_status() -> dict[str, Any]:
        # Runner (SCH-9) writes runner.json into its state dir, which defaults
        # to the database's folder. Match that default exactly.
        path = settings.runner_status_file or (settings.database_path.parent / "runner.json")
        if not path.is_file():
            return {"status": "not-reported", "message": "Runner heartbeat is not available yet."}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("expected a JSON object")
            return raw
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            return {"status": "unavailable", "message": f"Runner status file could not be read: {exc}"}

    def project_tree(store: Store, project_id: str) -> list[dict[str, Any]]:
        seen: set[str] = set()

        def make(node: dict[str, Any]) -> dict[str, Any]:
            if node["id"] in seen:
                return {**node, "children": [], "subtree_counts": {}}
            seen.add(node["id"])
            children = [make(child) for child in store.list_nodes(project_id, parent_id=node["id"])]
            counts = Counter([node["status"]])
            for child in children:
                counts.update(child["subtree_counts"])
            return {**node, "children": children, "subtree_counts": dict(counts)}

        return [make(root) for root in store.list_nodes(project_id, parent_id=None)]

    def project_summary(store: Store, project: dict[str, Any]) -> dict[str, Any]:
        nodes = _all_nodes(store, project["id"])
        counts = Counter(n["status"] for n in nodes)
        done = counts.get("done", 0)
        total = len(nodes)
        jobs = store.list_jobs(project["id"], limit=10000)
        running = [j for j in jobs if j.get("status") == "running"]
        last_event = store.conn.execute(
            "SELECT time, message, type FROM events WHERE project_id=? ORDER BY time DESC, id DESC LIMIT 1",
            (project["id"],),
        ).fetchone()
        settings_block = project.get("settings") or {}
        budget = settings_block.get("budget") or settings_block.get("budgets") or {}
        if not isinstance(budget, dict):
            budget = {}
        budget_limit = budget.get("max_tokens", budget.get("max_total_tokens", budget.get("total_tokens")))
        try:
            budget_limit = int(budget_limit) if budget_limit is not None else None
            if budget_limit is not None and budget_limit < 0:
                budget_limit = None
        except (TypeError, ValueError):
            budget_limit = None
        tokens = sum(int(j.get("tokens_in") or 0) + int(j.get("tokens_out") or 0) for j in jobs)
        budget_percent = round(tokens * 100 / budget_limit, 1) if budget_limit else None
        return {
            **project,
            "node_count": total,
            "node_counts": dict(counts),
            "percent_done": round(done * 100 / total, 1) if total else 0.0,
            "last_activity": dict(last_event) if last_event else None,
            "current_job": running[0] if running else None,
            "job_count": len(jobs),
            "tokens_used": tokens,
            "budget": budget,
            "budget_limit_tokens": budget_limit,
            "budget_percent": budget_percent,
            "next_step": next_step(project, nodes, jobs),
            **project_phase_summary(
                nodes,
                {nid: [j for j in jobs if j.get("node_id") == nid] for nid in (n["id"] for n in nodes)},
                project,
            ),
        }

    def node_page_data(store: Store, project_id: str, node: dict[str, Any]) -> dict[str, Any]:
        requirements = store.list_requirements(node["id"])
        tests = store.list_test_records(node["id"])
        jobs = [j for j in store.list_jobs(project_id, limit=10000) if j.get("node_id") == node["id"]]
        artifacts = store.list_artifacts(project_id, node_id=node["id"])
        approvals = store.list_approvals(node["id"])
        matrix = []
        for requirement in requirements:
            matched = [test for test in tests if requirement["id"] in test.get("requirement_ids", [])]
            matrix.append({"requirement": requirement, "tests": matched})
        return {
            "requirements": requirements, "tests": tests, "jobs": jobs,
            "artifacts": artifacts, "approvals": approvals, "traceability": matrix,
            "approval_stages": {a.get("stage"): a.get("decision") for a in approvals},
        }

    def _service_socket() -> Path | None:
        import os

        state = Path(os.environ.get("NAI_STATE_DIR", settings.database_path.parent)).expanduser().resolve()
        sock = state / "service.sock"
        return sock if sock.exists() else None

    def service_call(cmd: str, **kwargs: Any) -> dict[str, Any]:
        from nai.service.protocol import request as service_request

        sock = _service_socket()
        if not sock:
            raise RuntimeError("Service supervisor is not running")
        resp = service_request(sock, cmd, **kwargs)
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error") or "service command failed")
        return resp.get("data") or {}

    def save_intake_answers(pid: str, answers: dict[str, str]) -> None:
        """Merge answers into project settings and mark the round submitted.

        Runs synchronously (not via the command queue) so the redirect after a
        form post already renders the submitted state instead of a stale form
        with cleared textareas. ``answer_intake`` applies the same merge, so the
        queued command stays idempotent.
        """
        if not answers:
            return
        store = writable_store()
        try:
            project = store.get_project(pid)
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found")
            settings_obj = dict(project.get("settings") or {})
            intake = dict(settings_obj.get("intake") or {})
            saved = dict(intake.get("answers") or {})
            saved.update({str(k): str(v).strip() for k, v in answers.items() if str(v).strip()})
            intake["answers"] = saved
            settings_obj["intake"] = intake
            settings_obj["intake_waiting"] = False
            store.update_project(pid, settings=settings_obj)
            store.record_event(pid, "project.intake_answers",
                               "Owner answered Info Gathering questions",
                               data={"question_ids": sorted(answers)})
        finally:
            store.close()

    def enqueue_command(pid: str, action: str, nid: str | None = None, payload: dict | None = None):
        """All state changes go through the commands table (STO-3)."""
        if not settings.database_path.is_file():
            raise HTTPException(status_code=503, detail="N-AI database not found")
        store = Store(settings.database_path, read_only=False)
        try:
            return store.enqueue_command(pid, action, node_id=nid, payload=payload or {})
        finally:
            store.close()

    def writable_store() -> Store:
        if not settings.database_path.is_file():
            raise HTTPException(status_code=503, detail="N-AI database not found")
        return Store(settings.database_path, read_only=False)

    def read_store() -> Store:
        if not settings.database_path.is_file():
            raise HTTPException(status_code=503, detail="N-AI database not found")
        return Store(settings.database_path, read_only=True)

    return AppContext(
        settings=settings,
        templates=templates,
        model_client=model_client,
        open_store=open_store,
        get_store=get_store,
        render=render,
        project_or_404=project_or_404,
        node_or_404=node_or_404,
        runner_status=runner_status,
        project_tree=project_tree,
        project_summary=project_summary,
        node_page_data=node_page_data,
        tool_rows=_tool_rows,
        worker_rows=_worker_rows,
        service_call=service_call,
        save_intake_answers=save_intake_answers,
        enqueue_command=enqueue_command,
        writable_store=writable_store,
        read_store=read_store,
    )
