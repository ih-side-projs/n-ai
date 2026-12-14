"""Shared state and helpers for the N-AI web dashboard."""

from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import bleach
import mistune
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.templating import Jinja2Templates

from nai.store import Store

from ..langs import registry as language_registry
from ..langs import support as language_support

PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = PACKAGE_DIR / "templates"
STATIC_DIR = PACKAGE_DIR / "static"
MARKDOWN = mistune.create_markdown(escape=True, plugins=["table", "strikethrough", "task_lists"])
ALLOWED_TAGS = set(bleach.sanitizer.ALLOWED_TAGS) | {
    "p", "pre", "code", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote",
    "ul", "ol", "li", "table", "thead", "tbody", "tr", "th", "td", "input", "del", "br",
}
ALLOWED_ATTRS = {
    **bleach.sanitizer.ALLOWED_ATTRIBUTES,
    "a": ["href", "title", "rel"],
    "code": ["class"],
    "th": ["align"], "td": ["align"],
    "input": ["type", "checked", "disabled"],
}


@dataclass(frozen=True)
class WebSettings:
    database_path: Path
    llama_swap_url: str | None = None
    llama_swap_key: str | None = None
    runner_status_file: Path | None = None
    bearer_token: str | None = None
    event_poll_seconds: float = 1.0
    max_view_bytes: int = 1_000_000
    output_roots: tuple[Path, ...] = ()

    @classmethod
    def from_env(cls, database_path: str | Path | None = None) -> WebSettings:
        db_path = Path(database_path or os.environ.get("NAI_DB_PATH", ".nai/nai.sqlite3")).expanduser().resolve()
        status = os.environ.get("NAI_RUNNER_STATUS_FILE")
        raw_roots = os.environ.get("NAI_OUTPUT_ROOTS", "")
        output_roots = tuple(
            Path(item).expanduser().resolve()
            for item in raw_roots.split(os.pathsep)
            if item.strip()
        )
        return cls(
            database_path=db_path,
            llama_swap_url=os.environ.get("NAI_LLAMA_SWAP_URL") or os.environ.get("LLAMA_SWAP_URL"),
            llama_swap_key=os.environ.get("NAI_LLAMA_SWAP_KEY") or os.environ.get("LLAMA_SWAP_KEY"),
            runner_status_file=Path(status).expanduser().resolve() if status else None,
            bearer_token=os.environ.get("NAI_WEB_TOKEN"),
            event_poll_seconds=max(0.25, float(os.environ.get("NAI_WEB_EVENT_POLL_SECONDS", "1"))),
            output_roots=output_roots,
        )


def _language_options() -> list[dict[str, str]]:
    """Supported languages for the intake and settings dropdowns (registry-derived)."""
    options: list[dict[str, str]] = []
    for language_id in language_support.supported_languages():
        adapter = language_registry.get(language_id)
        options.append({
            "id": adapter.id,
            "display_name": adapter.display_name,
            "stack_hint": adapter.stack_hint,
            "test_framework": adapter.test_framework,
        })
    return options


def render_markdown(source: str) -> str:
    """Render a safe Markdown subset; raw HTML is escaped and output sanitized."""
    rendered = MARKDOWN(source or "")
    return bleach.clean(rendered, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRS,
                        protocols={"http", "https", "mailto"}, strip=True)


def _format_duration(value: Any) -> str:
    if value is None:
        return "—"
    seconds = max(0, int(float(value)))
    if seconds < 60:
        return f"{seconds}s"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {sec}s"
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins}m"


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


def _list_profiles(store: Store) -> list[dict[str, Any]]:
    rows = store.conn.execute("SELECT * FROM model_profiles ORDER BY name").fetchall()
    return [{"name": row["name"], "reasoner": json.loads(row["reasoner_json"]),
             "coder": json.loads(row["coder_json"]), "swap_cost_seconds": row["swap_cost_seconds"]}
            for row in rows]


def _job_belongs_to_project(store: Store, project_id: str, job_id: str) -> bool:
    row = store.conn.execute("SELECT 1 FROM jobs WHERE project_id=? AND id=?", (project_id, job_id)).fetchone()
    return row is not None


def _read_events(store: Store, project_id: str, *, job_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    sql = "SELECT * FROM events WHERE project_id=?"
    args: list[Any] = [project_id]
    if job_id:
        sql += " AND job_id=?"
        args.append(job_id)
    sql += " ORDER BY time DESC, id DESC LIMIT ?"
    args.append(_clamp(limit, 1, 1000))
    rows = store.conn.execute(sql, args).fetchall()
    result = []
    for row in reversed(rows):
        item = dict(row)
        item["data"] = json.loads(item.pop("data_json"))
        result.append(item)
    return result


def _events_after(settings: WebSettings, project_id: str, job_id: str | None,
                  last: tuple[str, str] | None) -> list[dict[str, Any]]:
    with Store(settings.database_path, read_only=True) as store:
        sql = "SELECT * FROM events WHERE project_id=?"
        args: list[Any] = [project_id]
        if job_id:
            sql += " AND job_id=?"
            args.append(job_id)
        if last:
            sql += " AND (time > ? OR (time = ? AND id > ?))"
            args.extend([last[0], last[0], last[1]])
        sql += " ORDER BY time, id LIMIT 100"
        rows = store.conn.execute(sql, args).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["data"] = json.loads(item.pop("data_json"))
            result.append(item)
        return result


async def _event_stream(settings: WebSettings, project_id: str, job_id: str | None,
                        last_event_id: str | None, request: Request):
    last: tuple[str, str] | None = None
    if last_event_id and "|" in last_event_id:
        timestamp, event_id = last_event_id.split("|", 1)
        last = (timestamp, event_id)
    else:
        # First connection: emit the latest 100 stored events, in chronological order.
        with Store(settings.database_path, read_only=True) as store:
            backlog = _read_events(store, project_id, job_id=job_id, limit=100)
        for item in backlog:
            event_id = f"{item['time']}|{item['id']}"
            last = (item["time"], item["id"])
            yield _sse_message(item, event_id)

    heartbeat_at = time.monotonic()
    while not await request.is_disconnected():
        try:
            events = await asyncio.to_thread(_events_after, settings, project_id, job_id, last)
        except (OSError, sqlite3.Error, ValueError) as exc:
            yield f"event: stream-error\ndata: {json.dumps({'error': str(exc)})}\n\n"
            await asyncio.sleep(max(2.0, settings.event_poll_seconds))
            continue
        for item in events:
            event_id = f"{item['time']}|{item['id']}"
            last = (item["time"], item["id"])
            yield _sse_message(item, event_id)
        if time.monotonic() - heartbeat_at > 15:
            yield ": keep-alive\n\n"
            heartbeat_at = time.monotonic()
        await asyncio.sleep(settings.event_poll_seconds)


def _sse_message(item: dict[str, Any], event_id: str) -> str:
    payload = {k: item.get(k) for k in ("id", "project_id", "node_id", "job_id", "time", "level", "type", "message", "data")}
    return f"id: {event_id}\nevent: log\ndata: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n"


def _worker_rows(store: Store) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read-only worker/task view; a pre-migration database simply has none."""
    try:
        worker_rows = [dict(row) for row in store.conn.execute(
            "SELECT id, name, capabilities_json, toolchains_json, last_seen, revoked"
            " FROM workers ORDER BY name, id"
        ).fetchall()]
        task_rows = [dict(row) for row in store.conn.execute(
            "SELECT t.id, t.recipe, t.status, t.redeliveries, t.snapshot_sha, t.updated_at,"
            " w.name AS worker_name FROM remote_tasks t LEFT JOIN workers w ON w.id=t.worker_id"
            " ORDER BY t.created_at DESC, t.id DESC LIMIT 25"
        ).fetchall()]
    except sqlite3.OperationalError:
        return [], []
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat(
        timespec="microseconds"
    ).replace("+00:00", "Z")
    workers: list[dict[str, Any]] = []
    for row in worker_rows:
        try:
            caps = json.loads(row.pop("capabilities_json") or "[]")
        except ValueError:
            caps = []
        try:
            tools = json.loads(row.pop("toolchains_json") or "{}")
        except ValueError:
            tools = {}
        workers.append({
            **row,
            "capabilities": caps if isinstance(caps, list) else [],
            "toolchains": tools if isinstance(tools, dict) else {},
            "revoked": bool(row.get("revoked")),
            "online": not row.get("revoked") and str(row.get("last_seen") or "") >= cutoff,
        })
    return workers, task_rows


def _tool_rows(store: Store) -> list[dict[str, Any]]:
    rows = []
    for t in store.list_tool_defs():
        item = dict(t)
        item["parameters"] = t.get("parameters_json") or t.get("parameters") or "{}"
        if isinstance(item["parameters"], str):
            try:
                item["parameters"] = json.loads(item["parameters"])
            except json.JSONDecodeError:
                item["parameters"] = {}
        item["side_effects"] = str(t.get("side_effects") or "none") not in ("none", "0", "false", "False", "")
        rows.append(item)
    return rows


def _list_project_files(workspace: Path, *, max_files: int = 500, max_depth: int = 7) -> list[dict[str, Any]]:
    try:
        root = workspace.resolve(strict=True)
    except OSError:
        return []
    if not root.is_dir():
        return []
    ignored = {".git", ".nai", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
               ".mypy_cache", ".ruff_cache", ".tox", ".nox", "dist", "build", "coverage", ".next"}
    files: list[dict[str, Any]] = []
    for directory, dirs, names in os.walk(root, followlinks=False):
        current = Path(directory)
        depth = len(current.relative_to(root).parts)
        dirs[:] = [d for d in sorted(dirs) if d not in ignored and not d.startswith(".") and not (current / d).is_symlink()]
        if depth >= max_depth:
            dirs[:] = []
        for name in sorted(names):
            if name.startswith(".") or name in {".DS_Store"}:
                continue
            path = current / name
            if path.is_symlink() or not path.is_file():
                continue
            try:
                resolved = path.resolve(strict=True)
                if root not in resolved.parents or resolved.stat().st_size > 100_000_000:
                    continue
                stat = resolved.stat()
            except OSError:
                continue
            relative = resolved.relative_to(root).as_posix()
            files.append({"path": relative, "name": name, "size": stat.st_size,
                          "modified": int(stat.st_mtime)})
            if len(files) >= max_files:
                break
        if len(files) >= max_files:
            break
    return sorted(files, key=lambda x: x["path"].lower())


def _safe_workspace_path(workspace: Path, relative_path: str, *, allow_hidden: bool) -> Path:
    try:
        root = workspace.expanduser().resolve(strict=True)
    except OSError as exc:
        raise HTTPException(status_code=404, detail="Project workspace does not exist") from exc
    if not relative_path or "\x00" in relative_path:
        raise HTTPException(status_code=404, detail="File not found")
    rel = Path(relative_path)
    if rel.is_absolute() or any(part in {"..", ""} for part in rel.parts):
        raise HTTPException(status_code=404, detail="File not found")
    if not allow_hidden and any(part.startswith(".") for part in rel.parts):
        raise HTTPException(status_code=404, detail="File not found")
    try:
        candidate = (root / rel).resolve(strict=True)
    except OSError as exc:
        raise HTTPException(status_code=404, detail="File not found") from exc
    if candidate == root or root not in candidate.parents or not candidate.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return candidate


def _view_workspace_file(request: Request, path: Path, relative_path: str, *, project: dict[str, Any],
                        download: bool, max_bytes: int, templates: Jinja2Templates, csrf_token: str):
    size = path.stat().st_size
    if not download and size > max_bytes:
        raise HTTPException(status_code=413, detail=f"File is too large to preview ({size} bytes; limit {max_bytes})")
    if download:
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileResponse(path, media_type=media_type, filename=path.name)
    text_suffixes = {".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".toml", ".yaml", ".yml",
                     ".md", ".markdown", ".sql", ".sh", ".css", ".html", ".xml", ".ini", ".cfg",
                     ".txt", ".log", ".csv", ".rst", ".conf"}
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if not (media_type.startswith("text/") or path.suffix.lower() in text_suffixes):
        return FileResponse(path, media_type=media_type, filename=path.name)
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=415, detail="File is not UTF-8 text; use download instead") from exc
    markdown_html = render_markdown(content) if path.suffix.lower() in {".md", ".markdown"} else None
    return templates.TemplateResponse(request=request, name="file_view.html",
        context={"request": request, "csrf_token": csrf_token, "project": project, "filename": path.name,
                 "relative_path": relative_path, "content": content, "markdown_html": markdown_html,
                 "download_url": request.url.path + "?download=true", "active_page": "artifacts"})
