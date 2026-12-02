"""Approvals and escalations pages and API endpoints."""

from __future__ import annotations

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse

from nai.store import Store

from ..context import AppContext


def register(app, ctx: AppContext) -> None:
    templates = ctx.templates
    get_store = ctx.get_store

    @app.get("/approvals", response_class=HTMLResponse)
    def approvals_page(request: Request, store: Store = Depends(get_store)):
        pending = []
        for p in store.list_projects():
            for n in store.list_nodes(p["id"]):
                if n.get("status") == "awaiting_approval":
                    pending.append({"project": p, "node": n})
        return templates.TemplateResponse(request=request, name="approvals.html",
            context={"request": request, "csrf_token": request.state.csrf_token,
                     "pending": pending, "active_page": "approvals"})

    @app.get("/api/approvals")
    def api_approvals(store: Store = Depends(get_store)):
        pending = []
        for p in store.list_projects():
            for n in store.list_nodes(p["id"]):
                if n.get("status") == "awaiting_approval":
                    pending.append({"project": p, "node": n})
        return {"approvals": pending}

    @app.get("/escalations", response_class=HTMLResponse)
    def escalations_page(request: Request, store: Store = Depends(get_store)):
        escalated = []
        for p in store.list_projects():
            for n in store.list_nodes(p["id"]):
                if n.get("status") in ("escalated", "failed", "blocked"):
                    escalated.append({"project": p, "node": n})
        return templates.TemplateResponse(request=request, name="escalations.html",
            context={"request": request, "csrf_token": request.state.csrf_token,
                     "escalated": escalated, "active_page": "escalations"})

    @app.get("/api/escalations")
    def api_escalations(store: Store = Depends(get_store)):
        escalated = []
        for p in store.list_projects():
            for n in store.list_nodes(p["id"]):
                if n.get("status") in ("escalated", "failed", "blocked"):
                    escalated.append({"project": p, "node": n})
        return {"escalations": escalated}
