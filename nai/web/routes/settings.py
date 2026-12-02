"""Project settings routes."""

from __future__ import annotations

from fastapi import Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from nai.store import Store

from ...langs import registry as language_registry
from ...langs import support as language_support
from ..context import AppContext
from ..helpers import _language_options


def register(app, ctx: AppContext) -> None:
    settings = ctx.settings
    templates = ctx.templates
    get_store = ctx.get_store

    @app.get("/projects/{project_id}/settings", response_class=HTMLResponse)
    def project_settings_page(project_id: str, request: Request, store: Store = Depends(get_store)):
        project = store.get_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        settings = project.get("settings") or {}
        return templates.TemplateResponse(request=request, name="settings.html",
            context={"request": request, "csrf_token": request.state.csrf_token,
                     "project": project, "settings": settings, "active_page": "projects",
                     "languages": _language_options()})

    @app.post("/projects/{project_id}/settings")
    async def project_settings_save(
        project_id: str, request: Request,
        max_requirements: int = Form(8), max_functions: int = Form(10),
        max_components: int = Form(7), max_depth: int = Form(4),
        budget_limit_tokens: int = Form(0), test_commands: str = Form(""),
        backup_location: str = Form(""), target_language: str = Form("python"),
    ):
        store = Store(settings.database_path, read_only=False)
        try:
            project = store.get_project(project_id)
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
            try:
                language_id = language_support.require_supported(
                    target_language.strip() or language_registry.DEFAULT_LANGUAGE
                )
            except language_registry.UnknownLanguageError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            adapter = language_registry.get(language_id)
            current = dict(project.get("settings") or {})
            limits = dict(current.get("size_limits") or current)
            limits.update({
                "max_requirements_per_component": max_requirements,
                "max_public_functions_per_component": max_functions,
                "max_components_per_level": max_components,
                "max_depth": max_depth,
            })
            current.update({
                "max_requirements_per_component": max_requirements,
                "max_public_functions_per_component": max_functions,
                "max_components_per_level": max_components,
                "max_depth": max_depth,
                "budget_limit_tokens": budget_limit_tokens or None,
                "test_commands": [c.strip() for c in test_commands.splitlines() if c.strip()],
                "backup_location": backup_location.strip() or None,
                "language": adapter.id,
                "target_env": {**(current.get("target_env") or {}), "language": adapter.stack_hint},
            })
            store.update_project(project_id, settings=current)
            store.record_event(project_id, "project.settings_updated", "Project settings updated via dashboard",
                               level="info", data={"limits": limits})
        finally:
            store.close()
        return RedirectResponse(url=f"/projects/{project_id}/settings", status_code=303)
