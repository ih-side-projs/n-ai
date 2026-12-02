"""FastAPI dashboard for N-AI (SS-WEB)."""

from __future__ import annotations

import asyncio
import html
import json
import mimetypes
import os
import sqlite3
import time
from collections import Counter
from collections.abc import Generator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from typing import Any

import bleach
import mistune
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from nai.store import Store, StoreError

from ..langs import registry as language_registry
from ..langs import selection
from ..langs import support as language_support
from ..workflow import (
    DESIGN,
    IMPLEMENTATION,
    INFO_GATHERING,
    filter_tree_to_phase,
    next_step,
    node_phase,
    project_phase_summary,
)
from .context import AppContext, build_app_context
from .helpers import (
    ALLOWED_ATTRS,
    ALLOWED_TAGS,
    MARKDOWN,
    PACKAGE_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    WebSettings,
    _clamp,
    _event_stream,
    _events_after,
    _format_duration,
    _job_belongs_to_project,
    _language_options,
    _list_profiles,
    _list_project_files,
    _read_events,
    _safe_workspace_path,
    _sse_message,
    _tool_rows,
    _view_workspace_file,
    _worker_rows,
    render_markdown,
)
from .metrics import _all_nodes, build_project_metrics
from .models import ModelServerClient, ModelServerError
from .routes import api as api_routes
from .routes import approvals as approvals_routes
from .routes import assets as assets_routes
from .routes import basic as basic_routes
from .routes import controls as controls_routes
from .routes import node_actions as node_actions_routes
from .routes import projects as projects_routes
from .routes import service as service_routes
from .routes import settings as settings_routes
from .routes import tools as tools_routes
from .routes import workers as workers_routes
from .security import new_csrf_token, verify_bearer_or_cookie, verify_same_origin, verify_token

__all__ = [
    "ALLOWED_ATTRS",
    "ALLOWED_TAGS",
    "Any",
    "AppContext",
    "Counter",
    "DESIGN",
    "Depends",
    "FastAPI",
    "File",
    "FileResponse",
    "Form",
    "Generator",
    "HTMLResponse",
    "HTTPException",
    "IMPLEMENTATION",
    "INFO_GATHERING",
    "JSONResponse",
    "Jinja2Templates",
    "MARKDOWN",
    "ModelServerClient",
    "ModelServerError",
    "PACKAGE_DIR",
    "Path",
    "RedirectResponse",
    "Request",
    "STATIC_DIR",
    "StaticFiles",
    "Store",
    "StoreError",
    "StreamingResponse",
    "TEMPLATES_DIR",
    "UploadFile",
    "WebSettings",
    "_all_nodes",
    "_clamp",
    "_event_stream",
    "_events_after",
    "_format_duration",
    "_job_belongs_to_project",
    "_language_options",
    "_list_profiles",
    "_list_project_files",
    "_read_events",
    "_safe_workspace_path",
    "_sse_message",
    "_tool_rows",
    "_view_workspace_file",
    "_worker_rows",
    "asyncio",
    "bleach",
    "build_app_context",
    "build_project_metrics",
    "create_app",
    "dataclass",
    "datetime",
    "escape",
    "filter_tree_to_phase",
    "html",
    "json",
    "language_registry",
    "language_support",
    "mimetypes",
    "mistune",
    "new_csrf_token",
    "next_step",
    "node_phase",
    "os",
    "project_phase_summary",
    "render_markdown",
    "selection",
    "sqlite3",
    "time",
    "timedelta",
    "timezone",
    "verify_bearer_or_cookie",
    "verify_same_origin",
    "verify_token",
]


def create_app(
    database_path: str | Path | None = None,
    *,
    settings: WebSettings | None = None,
    llama_swap_url: str | None = None,
    llama_swap_key: str | None = None,
    runner_status_file: str | Path | None = None,
    bearer_token: str | None = None,
    event_poll_seconds: float = 1.0,
) -> FastAPI:
    """Create the dashboard app. The web process only opens read-only Store connections."""
    if settings is None:
        settings = WebSettings.from_env(database_path)
        overrides = {}
        if llama_swap_url is not None:
            overrides["llama_swap_url"] = llama_swap_url
        if llama_swap_key is not None:
            overrides["llama_swap_key"] = llama_swap_key
        if runner_status_file is not None:
            overrides["runner_status_file"] = Path(runner_status_file).expanduser().resolve()
        if bearer_token is not None:
            overrides["bearer_token"] = bearer_token
        if event_poll_seconds != 1.0:
            overrides["event_poll_seconds"] = max(0.25, event_poll_seconds)
        if overrides:
            settings = WebSettings(**{**settings.__dict__, **overrides})
    else:
        settings = WebSettings(
            database_path=Path(settings.database_path).expanduser().resolve(),
            llama_swap_url=settings.llama_swap_url,
            llama_swap_key=settings.llama_swap_key,
            runner_status_file=Path(settings.runner_status_file).expanduser().resolve() if settings.runner_status_file else None,
            bearer_token=settings.bearer_token,
            event_poll_seconds=max(0.25, settings.event_poll_seconds),
            max_view_bytes=settings.max_view_bytes,
            output_roots=tuple(Path(p).expanduser().resolve() for p in settings.output_roots),
        )

    app = FastAPI(title="N-AI", version="0.1.0", docs_url="/api/docs", redoc_url=None)
    app.state.settings = settings
    app.state.model_client = ModelServerClient(settings.llama_swap_url, settings.llama_swap_key)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["pretty_json"] = lambda value: json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True)
    templates.env.filters["markdown"] = render_markdown
    templates.env.filters["duration"] = _format_duration
    app.state.templates = templates

    @app.middleware("http")
    async def security_headers_and_csrf(request: Request, call_next):
        csrf_cookie = request.cookies.get("nai_csrf")
        csrf = csrf_cookie or new_csrf_token()
        request.state.csrf_token = csrf

        if settings.bearer_token and request.url.path not in {"/auth", "/healthz"} and not request.url.path.startswith("/static/"):
            if not verify_bearer_or_cookie(request, settings.bearer_token):
                if request.url.path.startswith("/api/") or request.headers.get("accept", "").startswith("application/json"):
                    return JSONResponse({"detail": "Authentication required"}, status_code=401)
                return RedirectResponse(url="/auth", status_code=303)

        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            try:
                verify_same_origin(request)
                supplied = request.headers.get("x-csrf-token")
                if not supplied:
                    # Read the form for CSRF, then replay the raw body so the
                    # endpoint can still bind Form(...) parameters.
                    raw = await request.body()
                    form = await request.form()
                    request.state.parsed_form = form
                    supplied = str(form.get("csrf_token") or "")

                    async def replay_receive():
                        return {"type": "http.request", "body": raw, "more_body": False}

                    request._receive = replay_receive
                verify_token(csrf_cookie, supplied)
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

        response = await call_next(request)
        if not csrf_cookie and request.method in {"GET", "HEAD"}:
            response.set_cookie("nai_csrf", csrf, httponly=False, secure=request.url.scheme == "https",
                                samesite="strict", path="/", max_age=86400 * 30)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        return response

    ctx = build_app_context(settings, templates, app.state.model_client)

    # Register route modules in the original global registration order.
    basic_routes.register(app, ctx)
    projects_routes.register(app, ctx)
    assets_routes.register(app, ctx)
    api_routes.register(app, ctx)
    settings_routes.register(app, ctx)
    approvals_routes.register(app, ctx)
    service_routes.register(app, ctx)
    workers_routes.register(app, ctx)
    tools_routes.register(app, ctx)
    node_actions_routes.register(app, ctx)
    controls_routes.register(app, ctx)

    return app
