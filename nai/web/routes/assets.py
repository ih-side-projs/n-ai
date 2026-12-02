"""Models, artifacts and workspace file routes."""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from nai.store import Store

from ..context import AppContext
from ..helpers import _list_profiles, _list_project_files, _safe_workspace_path, _view_workspace_file
from ..models import ModelServerClient, ModelServerError


def register(app, ctx: AppContext) -> None:
    settings = ctx.settings
    templates = ctx.templates
    render = ctx.render
    get_store = ctx.get_store
    project_or_404 = ctx.project_or_404

    @app.get("/models", response_class=HTMLResponse)
    def models_page(request: Request, store: Store = Depends(get_store)):
        from ...config import load_config

        profiles = _list_profiles(store)
        stored_names = {p["name"] for p in profiles}
        cfg = load_config()
        # Include the built-in default profile so model ids are always editable,
        # even before any profile has been saved to the store.
        known = set(stored_names)
        for name, profile in cfg.profiles.items():
            if name not in known:
                profiles.append({"name": name, "reasoner": profile.reasoner.to_dict(),
                                 "coder": profile.coder.to_dict(),
                                 "swap_cost_seconds": profile.swap_cost_seconds})
        snapshot = app.state.model_client.snapshot()
        model_ids = []
        for model in snapshot.get("models") or []:
            if isinstance(model, dict) and model.get("id"):
                model_ids.append(str(model["id"]))
        return render(request, "models.html", {"profiles": profiles, "snapshot": snapshot,
                      "active_page": "models", "smoke_result": None, "message": None,
                      "stored_names": stored_names, "model_ids": model_ids})

    @app.post("/models/profile")
    async def models_save_profile(request: Request):
        """Persist a model profile (default: built-in ids) from the dashboard."""
        form = getattr(request.state, "parsed_form", None) or await request.form()
        name = str(form.get("name") or "default").strip() or "default"
        role = str(form.get("role") or "reasoner")
        model_id = str(form.get("model_id") or "").strip()
        if not model_id:
            raise HTTPException(status_code=400, detail="model_id is required")
        if role not in ("reasoner", "coder"):
            raise HTTPException(status_code=400, detail="role must be reasoner or coder")

        from ...config import load_config
        from ...models import ModelProfile, default_profile

        store = Store(settings.database_path, read_only=False)
        try:
            # Merge into the *stored* profile first, so editing one role does not
            # reset the other role (or ctx/sampling) back to config defaults.
            raw = store.get_model_profile(name)
            cfg = load_config()
            if raw:
                profile = ModelProfile.from_dict(name, {
                    "reasoner": raw.get("reasoner") or {},
                    "coder": raw.get("coder") or {},
                    "swap_cost_seconds": raw.get("swap_cost_seconds"),
                })
            elif name in cfg.profiles:
                profile = cfg.profiles[name]
            else:
                profile = default_profile()
            reasoner = profile.reasoner.to_dict()
            coder = profile.coder.to_dict()
            if role == "reasoner":
                reasoner["model_id"] = model_id
            else:
                coder["model_id"] = model_id
            sw = form.get("swap_cost_seconds")
            swap_cost = float(sw) if sw not in (None, "") else profile.swap_cost_seconds
            store.save_model_profile(name, reasoner, coder, swap_cost_seconds=swap_cost)
        finally:
            store.close()
        return RedirectResponse(url="/models", status_code=303)

    @app.post("/models/smoke-test", response_class=HTMLResponse)
    def models_smoke_test(request: Request, store: Store = Depends(get_store)):
        form = getattr(request.state, "parsed_form", None)
        if form is None:
            raise HTTPException(status_code=400, detail="Expected form data")
        model_id = str(form.get("model_id") or "").strip()
        if not model_id or len(model_id) > 300:
            raise HTTPException(status_code=400, detail="Select a valid model id")
        client: ModelServerClient = app.state.model_client
        snapshot = client.snapshot()
        available = {str(m.get("id")) for m in snapshot.get("models", []) if isinstance(m, dict) and m.get("id")}
        if model_id not in available:
            raise HTTPException(status_code=400, detail="Model id is not present in the configured /v1/models listing")
        try:
            result = client.smoke_test(model_id)
        except ModelServerError as exc:
            result = {"ok": False, "error": str(exc), "model_id": model_id}
        profiles = _list_profiles(store)
        return render(request, "models.html", {"profiles": profiles, "snapshot": client.snapshot(),
                      "active_page": "models", "smoke_result": result})

    @app.get("/projects/{project_id}/artifacts", response_class=HTMLResponse)
    def artifacts_page(project_id: str, request: Request, store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        artifacts = store.list_artifacts(project_id)
        files = _list_project_files(Path(project["workspace_path"]))
        return render(request, "artifacts.html", {"project": project, "artifacts": artifacts,
                      "files": files, "active_page": "artifacts"})

    @app.get("/projects/{project_id}/artifacts/{artifact_id}")
    def artifact_view(project_id: str, artifact_id: str, request: Request, download: bool = False,
                      store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        row = store.conn.execute(
            "SELECT * FROM artifacts WHERE project_id=? AND id=?", (project_id, artifact_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Artifact not found")
        path = _safe_workspace_path(Path(project["workspace_path"]), row["path"], allow_hidden=True)
        return _view_workspace_file(request, path, row["path"], project=project, download=download,
                                    max_bytes=settings.max_view_bytes, templates=templates,
                                    csrf_token=request.state.csrf_token)

    @app.get("/projects/{project_id}/files/{relative_path:path}")
    def project_file(project_id: str, relative_path: str, request: Request, download: bool = False,
                     store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        path = _safe_workspace_path(Path(project["workspace_path"]), relative_path, allow_hidden=False)
        return _view_workspace_file(request, path, relative_path, project=project, download=download,
                                    max_bytes=settings.max_view_bytes, templates=templates,
                                    csrf_token=request.state.csrf_token)
