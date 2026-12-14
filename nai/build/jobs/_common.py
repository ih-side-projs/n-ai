"""Shared helpers for the SS-BUILD job handlers: jobs, workspaces, manifests, adapters."""

from __future__ import annotations

import re
import shlex
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ... import layout, manifest, paths
from ...exec import PHASE_RUN, needs_shell, shell_argv
from ...langs import selection
from ...remote import routing as remote_routing
from ..tenv import (
    LintResult,
    TargetEnvManager,
    parse_target_env,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_job_result(ok: bool, **kwargs: Any) -> Any:
    try:
        from nai.sched import JobResult  # type: ignore

        return JobResult.success(**kwargs) if ok else JobResult.failure(kwargs.pop("error", "failed"), **kwargs)
    except Exception:
        return {"ok": ok, **kwargs}


def _unpack_cmd_result(res: Any) -> tuple[int, str]:
    """Adapt the SS-CORE Workspace.run_command return value across tuple / object / dict / str."""
    if isinstance(res, tuple) and len(res) >= 2:
        return int(res[0]), str(res[1])
    if isinstance(res, dict):
        rc = res.get("exit_code", res.get("returncode", 0))
        out = res.get("output", res.get("stdout", ""))
        return int(rc), str(out)
    if hasattr(res, "exit_code") or hasattr(res, "returncode"):
        rc = getattr(res, "exit_code", getattr(res, "returncode", 0))
        out = getattr(res, "output", None)
        if out is None:
            out = (getattr(res, "stdout", "") or "") + (getattr(res, "stderr", "") or "")
        return int(rc), str(out)
    text = str(res)
    m = re.search(r"(?:exit(?:ed)?(?:\s+with)?(?:\s+code)?[:\s]+)(-?\d+)", text, re.IGNORECASE)
    if m:
        return int(m.group(1)), text
    if text.startswith("ERROR:"):
        return 1, text
    return 0, text


def _exec_target(ctx: Any) -> Any:
    """The workspace's execution target, when the workspace exposes one."""
    return getattr(ctx.ws, "exec_target", None)


def _run_argv(
    ctx: Any,
    argv: Any,
    *,
    phase: str = PHASE_RUN,
    env_overrides: dict[str, str] | None = None,
    network: bool | None = None,
) -> tuple[int, str]:
    """Run argv through the workspace's execution target and unpack the result."""
    res = ctx.ws.run_argv(
        argv, phase=phase, env_overrides=env_overrides, network=network
    )
    return _unpack_cmd_result(res)


def _run_string(ctx: Any, command: str, **kwargs: Any) -> tuple[int, str]:
    """Run a command string; shell syntax becomes an explicit shell step."""
    argv = shell_argv(command) if needs_shell(command) else shlex.split(command)
    return _run_argv(ctx, argv, **kwargs)


def _cmd_timeout(ctx: Any) -> float:
    """The project's command timeout, used for both local and remote runs."""
    settings = (ctx.project or {}).get("settings") or {}
    try:
        return float(settings.get("cmd_timeout") or 600)
    except (TypeError, ValueError):
        return 600.0


def _ensure_target_env(ctx: Any, project: dict[str, Any], ws_root: Path, adapter: Any) -> tuple[Any, Any]:
    """Create the pinned environment only when the adapter uses one.

    Python builds inside ``.nai/venv``; Swift uses the host toolchain, so there
    is nothing to create.  Returns ``(tenv, manager)`` or ``(None, None)``.
    """
    if not adapter.needs_target_env():
        return None, None
    tenv = parse_target_env(project, ws_root)
    manager = TargetEnvManager(_exec_target(ctx))
    manager.ensure_env(ws_root, tenv)
    return tenv, manager


def _prepare_workspace(ctx: Any, project: dict[str, Any], ws_root: Path, adapter: Any) -> tuple[tuple[str, ...], str | None]:
    """Let the adapter regenerate the files it owns (for example ``Package.swift``).

    Returns ``(written, error)``; an error fails the job rather than running
    commands against a stale manifest.
    """
    try:
        written = tuple(adapter.prepare_workspace(project, ws_root))
    except Exception as exc:  # noqa: BLE001 - a broken adapter must fail the job, not crash it
        return (), f"{type(exc).__name__}: {exc}"
    for rel in written:
        path = ws_root / rel
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            continue
        try:
            manifest.record(ws_root, rel, node_id=ctx.job.get("node_id"), stage="generated", content=content)
        except (OSError, ValueError):
            pass
        ctx.artifact("code", content, Path(rel).name)
    return written, None


def _command_argv(
    ctx: Any, project: dict[str, Any], ws_root: Path, adapter: Any, command: Any
) -> tuple[list[str], dict[str, str]]:
    """Wrap an adapter command: Python runs inside its venv, others as declared.

    Accepts a ``Command``, an argv sequence or a plain command string; a string
    with shell syntax becomes an explicit shell step.
    """
    if isinstance(command, str):
        argv = shell_argv(command) if needs_shell(command) else shlex.split(command)
    else:
        argv = [str(part) for part in getattr(command, "argv", command)]
    if adapter.needs_target_env():
        tenv = parse_target_env(project, ws_root)
        return TargetEnvManager(_exec_target(ctx)).command_argv(ws_root, tenv, argv)
    return argv, {}


def _run_lint_gate(
    ctx: Any,
    project: dict[str, Any],
    ws_root: Path,
    node: dict[str, Any],
    adapter: Any,
    tenv: Any,
    tenv_mgr: Any,
    lint_targets: list[str],
    run_argv: Any,
) -> Any:
    """Run the adapter's lint command plus its platform import rules.

    An adapter without a lint command (Swift) skips the tool gate; its platform
    import rules still run, so a portable component cannot import SwiftUI, UIKit
    or AppKit.
    """
    platform = remote_routing.resolved_platform(ctx.store, project, node)
    findings: list[str] = []
    tools: list[str] = []
    raw_parts: list[str] = []
    passed = True
    if (
        lint_targets
        and tenv_mgr is not None
        and adapter.lint_command(project, ws_root, tuple(lint_targets)) is not None
    ):
        result = tenv_mgr.run_lint_gate(ws_root, tenv, lint_targets, run_argv=run_argv)
        passed = result.passed
        findings.extend(result.findings)
        tools.extend(result.tools_run)
        raw_parts.append(result.raw_output)
    platform_findings = adapter.platform_lint(project, node, ws_root, platform=platform)
    if platform_findings:
        passed = False
        findings.extend(platform_findings)
        tools.append("platform-imports")
        raw_parts.append("\n".join(platform_findings))
    return LintResult(
        passed=passed,
        findings=findings,
        raw_output="\n".join(part for part in raw_parts if part).strip(),
        tools_run=tools,
    )


def _workspace_root(ctx: Any) -> Path:
    if ctx.ws is not None and getattr(ctx.ws, "root", None) is not None:
        return Path(ctx.ws.root)
    wp = (ctx.project or {}).get("workspace_path")
    if not wp:
        raise RuntimeError("Project has no workspace_path configured")
    return Path(wp)


def _parent_contract(store: Any, node: dict[str, Any]) -> dict[str, Any] | None:
    if not node.get("parent_id"):
        return node.get("contract")
    parent = store.get_node(node["parent_id"])
    return parent.get("contract") if parent else node.get("contract")


def _safe_rel_test_path(raw_path: str, node: dict[str, Any], adapter: Any) -> str:
    """Normalise a model-supplied test path through the language adapter."""
    return adapter.normalize_test_path(raw_path, node)


def _adapter_for(
    project: dict[str, Any],
    node: dict[str, Any] | None = None,
    store: Any | None = None,
) -> Any:
    """Return the adapter that builds *node* (per-application selection).

    Resolution order lives in :mod:`nai.langs.selection`: the node's own
    application, the nearest ``application`` ancestor, then the project.  An
    undecided project raises ``UnknownLanguageError`` with an actionable message
    instead of silently assuming Python.
    """
    return selection.adapter_for_node(project, node, store)


def _node_project(ctx: Any) -> dict[str, Any]:
    """Project view scoped to the node's application (name, package, language).

    Single-application projects (and nodes outside an application) get the
    project unchanged, so the historical layout and naming are untouched.
    """
    project = ctx.project or {}
    node = getattr(ctx, "node", None) or {}
    store = getattr(ctx, "store", None)
    app = selection.application_of(store, node) if store is not None and node else None
    if app is None:
        return project
    settings = dict(project.get("settings") or {})
    app_settings = app.get("settings") or {}
    language = str(app_settings.get("language") or "").strip().lower()
    if language:
        settings["language"] = language
        settings["target_env"] = {**(settings.get("target_env") or {}), "language": language}
    settings["package_name"] = str(
        app_settings.get("package_name") or layout.slugify(str(app.get("name") or "app"))
    )
    return {**project, "name": app.get("name") or project.get("name"), "settings": settings}


def _node_workspace(ctx: Any) -> Path:
    """Workspace root for the node: ``apps/<application>/`` inside a multi-app project."""
    root = _workspace_root(ctx)
    node = getattr(ctx, "node", None) or {}
    store = getattr(ctx, "store", None)
    app = selection.application_of(store, node) if store is not None and node else None
    if app is None:
        return root
    return root / "apps" / layout.slugify(str(app.get("name") or "app"))


def _ensure_running(store: Any, node: dict[str, Any]) -> dict[str, Any]:
    if node["status"] == "ready":
        store.transition_node_status(node["id"], "running", note="Starting build job")
        return store.get_node(node["id"]) or node
    return node


def _fail_node(store: Any, node_id: str, reason: str, data: dict[str, Any] | None = None) -> None:
    cur = store.get_node(node_id)
    if cur is None:
        return
    if cur["status"] == "ready":
        store.transition_node_status(node_id, "running", note="Transitioned before failure")
        cur = store.get_node(node_id) or cur
    if cur["status"] in ("running", "verifying"):
        store.transition_node_status(node_id, "failed", note=reason, data=data)


def _job_context(node_id: str, job_kind: str, attempt: int, policy: Any, test_command: str | None = None) -> Any:
    from nai.workspace import JobContext

    return JobContext(
        node_id=node_id, job_kind=job_kind, attempt=attempt,
        policy=policy, test_command=test_command,
    )


def _path_policy(writable: tuple[str, ...], readonly: tuple[str, ...]) -> Any:
    from nai.workspace import PathPolicy

    return PathPolicy(writable=writable, readonly=readonly)


def _write_via_ws(ws: Any, ws_root: Path, rel_path: str, content: str) -> None:
    if ws is not None and hasattr(ws, "call"):
        res = ws.call("write_file", {"path": rel_path, "content": content})
        if isinstance(res, str) and res.startswith("ERROR:"):
            raise RuntimeError(res)
        target = paths.resolve_relative(ws_root, rel_path)
        if target.exists():
            return
    target = paths.resolve_relative(ws_root, rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def _guard_manifest(ctx: Any, ws_root: Path) -> Any | None:
    """Fail a job instead of silently overwriting a hand-edited tracked file."""
    force = bool((ctx.job.get("input_ref") or {}).get("force_manifest"))
    mismatches = manifest.detect_hand_edits(ctx.store, ctx.project, force=force)
    if mismatches and not force:
        details = ", ".join(f"{m.relpath} ({m.reason})" for m in mismatches[:5])
        return _make_job_result(False, error=f"hand edit detected: {details}")
    return None


def _record_touched(ctx: Any, ws_root: Path, node_id: str, stage: str) -> None:
    touched = sorted(getattr(ctx.ws, "touched", set()) or set())
    for rel in touched:
        try:
            manifest.record(ws_root, rel, node_id=node_id, stage=stage)
        except (OSError, ValueError):
            continue


__all__ = [
    "_adapter_for",
    "_cmd_timeout",
    "_command_argv",
    "_ensure_running",
    "_ensure_target_env",
    "_exec_target",
    "_fail_node",
    "_guard_manifest",
    "_job_context",
    "_make_job_result",
    "_node_project",
    "_node_workspace",
    "_parent_contract",
    "_path_policy",
    "_prepare_workspace",
    "_record_touched",
    "_run_argv",
    "_run_lint_gate",
    "_run_string",
    "_safe_rel_test_path",
    "_unpack_cmd_result",
    "_utc_now",
    "_workspace_root",
    "_write_via_ws",
]
