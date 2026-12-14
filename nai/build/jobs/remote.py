"""Remote routing helpers for the SS-BUILD job handlers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...remote import routing as remote_routing
from ...remote.recipes import spec_for
from ...remote.snapshots import default_snapshot_dir
from ...remote.target import RemoteTarget
from ._common import _adapter_for, _cmd_timeout, _node_workspace


def _remote_block(project: Any) -> dict[str, Any]:
    """``settings.remote`` when it is a table (enabled flag, waits, extra caps)."""
    settings = (project or {}).get("settings") or {}
    block = settings.get("remote") if isinstance(settings, dict) else None
    return block if isinstance(block, dict) else {}


def _argv_targets(argv: Any, ws_root: Path) -> list[str]:
    """Workspace-relative paths named in an argv (a recipe's ``targets``)."""
    root = ws_root.resolve()
    targets: list[str] = []
    for part in list(argv)[1:]:
        text = str(part)
        if not text or text.startswith("-") or "=" in text:
            continue
        path = Path(text)
        candidate = path if path.is_absolute() else (root / path)
        try:
            rel = candidate.resolve().relative_to(root).as_posix()
        except (ValueError, OSError):
            continue
        if rel not in targets and (root / rel).exists():
            targets.append(rel)
    return targets


def _snapshot_dir(ctx: Any, root: Path) -> Path:
    """Write snapshots where `nai remote serve` serves them: next to the store, not inside the project.

    They used to go to ``<workspace>/.nai/snapshots`` while the worker API reads ``<db dir>/snapshots``,
    so every claimed task's snapshot download was a 404."""
    db_path = getattr(ctx.store, "db_path", None)
    if db_path:
        return default_snapshot_dir(db_path)
    return root / ".nai" / "snapshots"   # store without a file (test doubles): no server to agree with


def _remote_target(
    ctx: Any,
    node: dict[str, Any],
    job_kind: str,
    recipe: str,
    *,
    params: dict[str, Any] | None = None,
    ws_root: Path | None = None,
) -> RemoteTarget | None:
    """A :class:`RemoteTarget` when this job's commands belong on a worker."""
    project = ctx.project
    block = _remote_block(project)
    if not remote_routing.remote_enabled(project):
        if remote_routing.node_platform(ctx.store, node) == remote_routing.MACOS:
            ctx.event(
                "remote.disabled",
                f"{node['name']} builds for macos but settings.remote.enabled is false; running locally",
                level="warning",
            )
        return None
    remote, reason = remote_routing.route_for(project, node, job_kind, store=ctx.store)
    if not remote:
        return None
    root = Path(ws_root or _node_workspace(ctx))
    adapter = _adapter_for(project, node, ctx.store)
    caps = set(spec_for(recipe).capabilities)
    platform = remote_routing.resolved_platform(ctx.store, project, node)
    if platform != "any":
        caps.add(platform)
    caps.update(str(c).strip().lower() for c in (block.get("capabilities") or []) if str(c).strip())
    ctx.event(
        "remote.routed",
        f"{job_kind} runs on a worker ({reason})",
        data={"recipe": recipe, "caps": sorted(caps)},
    )
    return RemoteTarget(
        root,
        ctx.store,
        project_id=project["id"],
        job_id=ctx.job.get("id"),
        recipe=recipe,
        params=params or {},
        required_caps=sorted(caps),
        snapshot_ignore=adapter.snapshot_ignore(),
        snapshot_dir=_snapshot_dir(ctx, root),
        cache_dirs=adapter.cache_dirs(),
        worker_wait_seconds=float(block.get("worker_wait_seconds", 60.0)),
        poll_seconds=float(block.get("poll_seconds", 0.25)),
        keep_snapshots=int(block.get("keep_snapshots", 5)),
        default_timeout=_cmd_timeout(ctx),
        on_note=lambda kind, message: ctx.event(kind, message),
    )


def _syntax_precheck(ws_root: Path, writable: tuple[str, ...], adapter: Any) -> str | None:
    """Adapter syntax check for files a macos worker would reject on import.

    ``implement`` stays on the orchestrator even for macos nodes (the coder is a
    model job); this hook catches the cheap mistakes before a round trip.
    """
    for rel in writable:
        if "*" in rel:
            continue
        path = ws_root / rel
        if not path.is_file():
            continue
        try:
            problem = adapter.check_syntax(path.read_text(encoding="utf-8", errors="replace"), rel)
        except Exception as exc:  # noqa: BLE001 - a broken adapter must not crash the job
            return f"{rel}: {type(exc).__name__}: {exc}"
        if problem:
            return f"{rel}: {problem}"
    return None


def _coder_command_policy(ctx: Any, node: dict[str, Any]) -> tuple[bool, bool]:
    """``(allow_bash, macos_remote)`` for a coder run.

    For macos components the coder cannot run commands: verification happens on
    a worker, so implement relies on verify feedback plus a syntax pre-check.
    """
    settings = (ctx.project or {}).get("settings") or {}
    macos_remote = remote_routing.remote_enabled(ctx.project) and (
        remote_routing.node_platform(ctx.store, node) == remote_routing.MACOS
    )
    allow_bash = bool(settings.get("coder_allow_bash", False)) and not macos_remote
    if macos_remote and settings.get("coder_allow_bash"):
        ctx.event(
            "remote.run_command_disabled",
            f"run_command is disabled for {node['name']}: macos components are verified on a worker",
            level="warning",
        )
    return allow_bash, macos_remote
