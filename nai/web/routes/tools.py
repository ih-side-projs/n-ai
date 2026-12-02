"""Tool registry routes."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from nai.store import Store

from ..context import AppContext


def register(app, ctx: AppContext) -> None:
    settings = ctx.settings
    templates = ctx.templates
    get_store = ctx.get_store
    _tool_rows = ctx.tool_rows

    @app.get("/tools", response_class=HTMLResponse)
    def tools_page(request: Request, store: Store = Depends(get_store)):
        from collections import defaultdict
        tools = _tool_rows(store)
        families = defaultdict(list)
        for t in tools:
            families[t.get("family", "uncategorized")].append(t)
        return templates.TemplateResponse(request=request, name="tools.html",
            context={"request": request, "csrf_token": request.state.csrf_token,
                     "families": dict(families), "active_page": "tools"})

    @app.get("/api/tools")
    def api_tools(store: Store = Depends(get_store)):
        return {"tools": _tool_rows(store)}

    @app.post("/tools/call")
    async def tools_call(request: Request, tool_name: str = Form(...), arguments: str = Form("{}"),
                         workspace: str | None = Form(None)):
        """Execute a registered tool through the same registry the MCP server uses.

        The tool runs in a sandbox rooted at the chosen workspace (default: the
        web process state dir). Errors come back as `ERROR:` strings (X3).
        """
        try:
            args = json.loads(arguments)
            if not isinstance(args, dict):
                raise ValueError("arguments must be a JSON object")
        except (json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON arguments: {exc}") from exc

        ws_root: Path | None = None
        try:
            from nai.tools.registry import get_registry
            from nai.tools.sandbox import Sandbox

            # Only allow sandbox roots that are registered project workspaces.
            # Never trust an arbitrary browser-supplied path (TLS-5).
            allowed_roots: set[Path] = set()
            if settings.database_path.is_file():
                # Open in this coroutine: a sync Store dependency would be created
                # in a worker thread and cannot be used from the event loop.
                with Store(settings.database_path, read_only=True) as store:
                    for proj in store.list_projects():
                        wp = (proj.get("workspace_path") or "").strip()
                        if wp:
                            allowed_roots.add(Path(wp).expanduser().resolve())
            allowed_roots.add((settings.database_path.parent / "tools-workspace").resolve())

            if workspace:
                candidate = Path(workspace).expanduser().resolve()
                if candidate not in allowed_roots:
                    raise ValueError("workspace must be a registered project workspace")
                ws_root = candidate
            else:
                ws_root = settings.database_path.parent / "tools-workspace"
            ws_root.mkdir(parents=True, exist_ok=True)
            sandbox = Sandbox(ws_root)
            registry = get_registry()
            result = registry.call_tool(tool_name, args, sandbox)
            is_error = result.startswith("ERROR:")
        except Exception as exc:  # noqa: BLE001 - tool failures are reported as data
            result = f"ERROR: {type(exc).__name__}: {exc}"
            is_error = True
        return JSONResponse({"tool": tool_name, "arguments": args,
                             "result": result, "isError": is_error,
                             "workspace": str(ws_root) if ws_root else None})
