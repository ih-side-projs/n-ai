"""Service supervisor routes."""

from __future__ import annotations

import html
from html import escape

from fastapi import Form, Request
from fastapi.responses import HTMLResponse

from ..context import AppContext


def register(app, ctx: AppContext) -> None:
    templates = ctx.templates
    _service_call = ctx.service_call

    @app.get("/service", response_class=HTMLResponse)
    def service_page(request: Request):
        try:
            data = _service_call("status")
        except Exception as exc:  # noqa: BLE001
            data = {"running": False, "error": str(exc), "children": {}, "jobs": {}}
        return templates.TemplateResponse(request=request, name="service.html",
            context={"request": request, "csrf_token": request.state.csrf_token,
                     "service": data, "active_page": "service"})

    @app.get("/service/logs/{name}")
    def service_logs(name: str, request: Request):
        try:
            text = _service_call("logs", name=name, lines=200)
        except Exception as exc:  # noqa: BLE001
            text = f"ERROR: {exc}"
        return HTMLResponse(
            '<!doctype html><html><head><title>nai service log</title>'
            '<link rel="stylesheet" href="/static/app.css"></head><body><main class="container">'
            f'<div class="page-heading"><h1>Log: {escape(name)}</h1><a class="button secondary" href="/service">Back</a></div>'
            f'<pre class="code-block">{html.escape(text)}</pre></main></body></html>'
        )

    @app.post("/service/control")
    async def service_control(request: Request, action: str = Form(...), target: str = Form(""),
                              argv: str = Form("")):
        try:
            if action == "stop":
                data = _service_call("stop")
            elif action == "restart":
                data = _service_call("restart", name=target)
            elif action == "exec":
                # WEB-13: browser must not control dangerous flags. Accept only
                # a spec path and optional -w workspace; the supervisor builds argv.
                import shlex

                try:
                    parts = shlex.split(argv)
                except ValueError as exc:
                    raise ValueError(f"invalid command: {exc}") from exc
                if not parts or any(p.startswith("-") and p != "-w" for p in parts):
                    raise ValueError("only a spec path and optional -w WORKSPACE are allowed")
                safe_argv: list[str] = []
                i = 0
                while i < len(parts):
                    if parts[i] == "-w":
                        if i + 1 >= len(parts):
                            raise ValueError("-w needs a workspace path")
                        safe_argv += ["-w", parts[i + 1]]
                        i += 2
                    else:
                        safe_argv.append(parts[i])
                        i += 1
                data = _service_call("exec", argv=safe_argv, name=target or None)
            elif action == "cancel":
                data = _service_call("cancel", id=target)
            else:
                raise ValueError(f"unknown action: {action}")
            msg = f"Service action '{escape(action)}' completed: {escape(str(data))}"
            level = "success"
        except Exception as exc:  # noqa: BLE001
            msg = f"Service action failed: {escape(str(exc))}"
            level = "error"
        return HTMLResponse(
            f'<div class="notice {level}" role="status">{msg} '
            '<a href="/service">Refresh</a></div>'
        )

    @app.get("/api/service")
    def api_service():
        try:
            return {"running": True, **_service_call("status")}
        except Exception as exc:  # noqa: BLE001
            return {"running": False, "error": str(exc)}
