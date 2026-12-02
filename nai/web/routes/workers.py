"""Remote worker and task routes."""

from __future__ import annotations

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse

from nai.store import Store

from ..context import AppContext


def register(app, ctx: AppContext) -> None:
    render = ctx.render
    get_store = ctx.get_store
    _worker_rows = ctx.worker_rows

    @app.get("/workers", response_class=HTMLResponse)
    def workers_page(request: Request, store: Store = Depends(get_store)):
        workers, tasks = _worker_rows(store)
        return render(request, "workers.html",
                      {"workers": workers, "tasks": tasks, "active_page": "workers"})

    @app.get("/api/workers")
    def api_workers(store: Store = Depends(get_store)):
        workers, tasks = _worker_rows(store)
        return {"workers": workers, "tasks": tasks}
