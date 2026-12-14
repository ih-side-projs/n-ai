"""Project control endpoints (pause, resume, cancel, reorder)."""

from __future__ import annotations

import json

from fastapi import Form, HTTPException, Request
from fastapi.responses import JSONResponse

from ..context import AppContext


def register(app, ctx: AppContext) -> None:
    _writable_store = ctx.writable_store

    @app.post("/projects/{project_id}/control/pause")
    async def control_pause(project_id: str, request: Request):
        store = _writable_store()
        try:
            store.enqueue_command(project_id, "pause")
            store.record_event(project_id, "project.paused", "Project paused via web UI", level="info")
        finally:
            store.close()
        return JSONResponse({"status": "ok", "message": "Pause command enqueued"})

    @app.post("/projects/{project_id}/control/resume")
    async def control_resume(project_id: str, request: Request):
        store = _writable_store()
        try:
            store.enqueue_command(project_id, "resume")
            store.record_event(project_id, "project.resumed", "Project resumed via web UI", level="info")
        finally:
            store.close()
        return JSONResponse({"status": "ok", "message": "Resume command enqueued"})

    @app.post("/projects/{project_id}/control/cancel")
    async def control_cancel(project_id: str, request: Request, job_id: str | None = Form(None)):
        store = _writable_store()
        try:
            if job_id:
                store.enqueue_command(project_id, "cancel_job", payload={"job_id": job_id})
                store.record_event(project_id, "job.cancel_requested", f"Job {job_id} cancel requested", level="warning")
            else:
                store.enqueue_command(project_id, "cancel")
                store.record_event(project_id, "project.cancel_requested", "Project cancel requested", level="warning")
        finally:
            store.close()
        return JSONResponse({"status": "ok", "message": "Cancel command enqueued"})

    @app.post("/projects/{project_id}/control/reorder")
    async def control_reorder(project_id: str, request: Request, node_order: str = Form(...)):
        try:
            order = json.loads(node_order)
            if not isinstance(order, list):
                raise ValueError
        except (json.JSONDecodeError, ValueError):
            raise HTTPException(status_code=400, detail="node_order must be a JSON array") from None
        store = _writable_store()
        try:
            store.enqueue_command(project_id, "reorder", payload={"order": order})
            store.record_event(project_id, "project.reordered", "Node priorities reordered", level="info")
        finally:
            store.close()
        return JSONResponse({"status": "ok", "message": "Reorder command enqueued"})
