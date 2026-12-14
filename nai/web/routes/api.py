"""JSON read-only API endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from nai.store import Store

from ...workflow import DESIGN, IMPLEMENTATION, filter_tree_to_phase, node_phase
from ..context import AppContext
from ..helpers import (
    _clamp,
    _event_stream,
    _job_belongs_to_project,
    _list_profiles,
    _list_project_files,
    _read_events,
    _safe_workspace_path,
)
from ..metrics import build_project_metrics


def register(app, ctx: AppContext) -> None:
    settings = ctx.settings
    get_store = ctx.get_store
    open_store = ctx.open_store
    project_or_404 = ctx.project_or_404
    node_or_404 = ctx.node_or_404
    runner_status = ctx.runner_status
    project_tree = ctx.project_tree
    project_summary = ctx.project_summary
    node_page_data = ctx.node_page_data

    # ------------------------------------------------------------------
    # JSON API (WEB-15): mirrors the read-only pages above.
    # ------------------------------------------------------------------
    @app.get("/api/projects")
    def api_projects(show_archived: str | None = None, store: Store = Depends(get_store)):
        show = str(show_archived or "").lower() in {"1", "true", "yes"}
        projects = [p for p in store.list_projects() if show or p.get("status") != "archived"]
        return {"projects": [project_summary(store, p) for p in projects]}

    @app.get("/api/projects/{project_id}")
    def api_project(project_id: str, store: Store = Depends(get_store)):
        project = project_summary(store, project_or_404(store, project_id))
        return {"project": project, "tree": project_tree(store, project_id), "runner": runner_status()}

    @app.get("/api/projects/{project_id}/phase")
    def api_phase(project_id: str, phase: str | None = None, store: Store = Depends(get_store)):
        """Named workflow phase state for a project (design/implementation/mixed)."""
        project = project_summary(store, project_or_404(store, project_id))
        tree = project_tree(store, project_id)
        if phase in (DESIGN, IMPLEMENTATION):
            tree = filter_tree_to_phase(tree, phase, project.get("per_node"))
        return {
            "phase": project["phase"],
            "design_count": project["design_count"],
            "implementation_count": project["implementation_count"],
            "selected_phase": phase if phase in (DESIGN, IMPLEMENTATION) else "all",
            "per_node": project["per_node"],
            "tree": tree,
        }

    @app.get("/api/projects/{project_id}/nodes/{node_id}")
    def api_node(project_id: str, node_id: str, store: Store = Depends(get_store)):
        _, node = node_or_404(store, project_id, node_id)
        data = node_page_data(store, project_id, node)
        phase = node_phase(node, data.get("jobs"))
        return {"node": node, **data, "phase": phase,
                "phase_label": "Design" if phase == DESIGN else "Implementation"}

    @app.get("/api/projects/{project_id}/logs")
    def api_logs(project_id: str, job_id: str | None = None, limit: int = 100,
                 store: Store = Depends(get_store)):
        project_or_404(store, project_id)
        if job_id and not _job_belongs_to_project(store, project_id, job_id):
            raise HTTPException(status_code=404, detail="Job not found")
        return {"events": _read_events(store, project_id, job_id=job_id, limit=_clamp(limit, 1, 1000))}

    @app.get("/api/projects/{project_id}/logs/stream")
    async def api_log_stream(project_id: str, request: Request, job_id: str | None = None):
        with open_store() as store:
            project_or_404(store, project_id)
            if job_id and not _job_belongs_to_project(store, project_id, job_id):
                raise HTTPException(status_code=404, detail="Job not found")
        # The generator opens short-lived read-only connections as it polls.
        last_event_id = request.headers.get("last-event-id")
        return StreamingResponse(
            _event_stream(settings, project_id, job_id, last_event_id, request),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
        )

    @app.get("/api/projects/{project_id}/metrics")
    def api_metrics(project_id: str, store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        return build_project_metrics(store, project)

    @app.get("/api/models")
    def api_models(store: Store = Depends(get_store)):
        return {"profiles": _list_profiles(store), "server": app.state.model_client.snapshot()}

    @app.get("/api/projects/{project_id}/artifacts")
    def api_artifacts(project_id: str, store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        return {"artifacts": store.list_artifacts(project_id),
                "files": _list_project_files(Path(project["workspace_path"]))}

    @app.get("/api/projects/{project_id}/artifacts/{artifact_id}")
    def api_artifact(project_id: str, artifact_id: str, store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        row = store.conn.execute(
            "SELECT * FROM artifacts WHERE project_id=? AND id=?", (project_id, artifact_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Artifact not found")
        path = _safe_workspace_path(Path(project["workspace_path"]), row["path"], allow_hidden=True)
        result = {"artifact": dict(row), "filename": path.name, "size": path.stat().st_size,
                  "download_url": f"/projects/{project_id}/artifacts/{artifact_id}?download=true"}
        if path.stat().st_size > settings.max_view_bytes:
            result["preview_available"] = False
            return result
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            result["preview_available"] = False
        else:
            result["preview_available"] = True
            result["content"] = content
            result["markdown"] = path.suffix.lower() in {".md", ".markdown"}
        return result

    @app.get("/api/projects/{project_id}/files")
    def api_files(project_id: str, store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        return {"files": _list_project_files(Path(project["workspace_path"]))}

    @app.get("/api/projects/{project_id}/files/{relative_path:path}")
    def api_file(project_id: str, relative_path: str, store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        path = _safe_workspace_path(Path(project["workspace_path"]), relative_path, allow_hidden=False)
        if path.stat().st_size > settings.max_view_bytes:
            raise HTTPException(status_code=413, detail="File exceeds preview limit")
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=415, detail="File is not UTF-8 text") from exc
        return {"path": relative_path, "filename": path.name, "content": content,
                "markdown": path.suffix.lower() in {".md", ".markdown"}}

    @app.get("/api/runner")
    def api_runner():
        return runner_status()
