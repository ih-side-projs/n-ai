"""Node edit and approval transport actions."""

from __future__ import annotations

from fastapi import Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from nai.store import Store

from ..context import AppContext


def register(app, ctx: AppContext) -> None:
    templates = ctx.templates
    get_store = ctx.get_store
    _writable_store = ctx.writable_store
    _read_store = ctx.read_store
    _enqueue_command = ctx.enqueue_command

    @app.get("/projects/{project_id}/nodes/{node_id}/edit", response_class=HTMLResponse)
    def node_edit_page(project_id: str, node_id: str, request: Request, store: Store = Depends(get_store)):
        project = store.get_project(project_id)
        node = store.get_node(node_id)
        if not project or not node or node.get("project_id") != project_id:
            raise HTTPException(status_code=404, detail="Node not found")
        approved_spec = ""
        for approval in reversed(store.list_approvals(node_id)):
            if approval.get("decision") == "approved" and approval.get("data"):
                approved_spec = approval["data"].get("spec_text", "")
                break
        current_spec = node.get("spec_text") or ""
        diff = []
        if approved_spec and approved_spec != current_spec:
            import difflib
            for line in difflib.unified_diff(approved_spec.splitlines(True), current_spec.splitlines(True), n=3):
                kind = "meta" if line.startswith(("---", "+++", "@@")) else \
                       "delete" if line.startswith("-") else \
                       "insert" if line.startswith("+") else "equal"
                diff.append({"type": kind, "text": line.rstrip("\n")})
        return templates.TemplateResponse(request=request, name="node_edit.html",
            context={"request": request, "csrf_token": request.state.csrf_token,
                     "project": project, "node": node, "current_spec": current_spec,
                     "approved_spec": approved_spec, "diff": diff, "active_page": "projects"})

    @app.post("/projects/{project_id}/nodes/{node_id}/edit")
    async def node_edit_submit(project_id: str, node_id: str, request: Request, spec_text: str = Form(...)):
        store = _writable_store()
        try:
            node = store.get_node(node_id)
            if not node or node.get("project_id") != project_id:
                raise HTTPException(status_code=404, detail="Node not found")
            store.update_node_spec(node_id, spec_text)
            store.recompute_project_hashes(project_id)
            store.record_event(project_id, "node.spec_edited", f"Spec updated for node {node_id}",
                               node_id=node_id, level="info", data={"action": "web_edit"})
        finally:
            store.close()
        return RedirectResponse(url=f"/projects/{project_id}/nodes/{node_id}", status_code=303)

    @app.post("/projects/{project_id}/nodes/{node_id}/approve")
    async def node_approve(project_id: str, node_id: str, request: Request,
                           note: str = Form(""), stage: str = Form("component-spec")):
        # STO-3: web never writes approvals/status directly; enqueue a command.
        if stage not in ("component-map", "interfaces", "component-spec", "escalation"):
            raise HTTPException(status_code=400, detail="invalid approval stage")
        store = _read_store()
        try:
            node = store.get_node(node_id)
            if not node or node.get("project_id") != project_id:
                raise HTTPException(status_code=404, detail="Node not found")
        finally:
            store.close()
        _enqueue_command(project_id, "approve", node_id, {"stage": stage, "note": note})
        return RedirectResponse(url=f"/projects/{project_id}/nodes/{node_id}", status_code=303)

    @app.post("/projects/{project_id}/nodes/{node_id}/reject")
    async def node_reject(project_id: str, node_id: str, request: Request,
                          note: str = Form(...), stage: str = Form("component-spec")):
        if stage not in ("component-map", "interfaces", "component-spec", "escalation"):
            raise HTTPException(status_code=400, detail="invalid approval stage")
        store = _read_store()
        try:
            node = store.get_node(node_id)
            if not node or node.get("project_id") != project_id:
                raise HTTPException(status_code=404, detail="Node not found")
        finally:
            store.close()
        _enqueue_command(project_id, "reject", node_id, {"stage": stage, "note": note})
        return RedirectResponse(url=f"/projects/{project_id}/nodes/{node_id}", status_code=303)

    @app.post("/projects/{project_id}/nodes/{node_id}/retry")
    async def node_retry(project_id: str, node_id: str, request: Request):
        store = _read_store()
        try:
            node = store.get_node(node_id)
            if not node or node.get("project_id") != project_id:
                raise HTTPException(status_code=404, detail="Node not found")
        finally:
            store.close()
        # CommandProcessor._retry_node resets the budget and does not add an attempt.
        _enqueue_command(project_id, "retry_node", node_id, {})
        return RedirectResponse(url=f"/projects/{project_id}/nodes/{node_id}", status_code=303)

    @app.post("/projects/{project_id}/nodes/{node_id}/rerun_stage")
    async def node_rerun_stage(project_id: str, node_id: str, request: Request, stage: str = Form(...)):
        store = _writable_store()
        try:
            store.enqueue_command(project_id, "rerun_stage", node_id=node_id, payload={"stage": stage})
            store.record_event(project_id, "node.rerun_stage", f"Stage '{stage}' re-run requested",
                               node_id=node_id, level="info", data={"stage": stage})
        finally:
            store.close()
        return RedirectResponse(url=f"/projects/{project_id}/nodes/{node_id}", status_code=303)

    @app.post("/projects/{project_id}/nodes/{node_id}/mark_stale")
    async def node_mark_stale(project_id: str, node_id: str, request: Request, note: str = Form("")):
        store = _writable_store()
        try:
            store.transition_node_status(node_id, "stale", note=note or "Marked stale via web UI")
            store.record_event(project_id, "node.stale", f"Node {node_id} marked stale",
                               node_id=node_id, level="warning", data={"note": note})
        finally:
            store.close()
        return RedirectResponse(url=f"/projects/{project_id}/nodes/{node_id}", status_code=303)
