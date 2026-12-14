"""BLD-2 ``contract_stub`` job handler."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ... import manifest
from ...exec import PHASE_RUN, PHASE_SETUP
from ._common import (
    _adapter_for,
    _ensure_running,
    _ensure_target_env,
    _fail_node,
    _guard_manifest,
    _job_context,
    _make_job_result,
    _node_project,
    _node_workspace,
    _parent_contract,
    _path_policy,
    _prepare_workspace,
    _run_string,
    _write_via_ws,
)

# ---------------------------------------------------------------------------
# BLD-2: contract_stub
# ---------------------------------------------------------------------------


def handle_contract_stub(ctx: Any) -> Any:
    """Generate and validate importable contract stubs from frozen parent contract (BLD-2)."""
    ctx.check()
    project = ctx.project
    node = _ensure_running(ctx.store, ctx.node)
    project = _node_project(ctx)
    ws_root = _node_workspace(ctx)
    guard = _guard_manifest(ctx, ws_root)
    if guard is not None:
        return guard
    parent_contract = _parent_contract(ctx.store, node)

    adapter = _adapter_for(project, node, ctx.store)
    _tenv, tenv_mgr = _ensure_target_env(ctx, project, ws_root, adapter)
    py_exe = (
        str(tenv_mgr.venv_python(ws_root, _tenv))
        if tenv_mgr is not None and _tenv is not None
        else None
    )
    stub_res = adapter.render_stub(project, node, parent_contract)
    writable = tuple(f.rel_path for f in stub_res.files)
    policy = _path_policy(writable=writable, readonly=("tests/**", ".nai/**"))

    with ctx.ws.job_context(_job_context(node["id"], "contract_stub", ctx.job.get("attempt", 1), policy)):
        for sf in stub_res.files:
            _write_via_ws(ctx.ws, ws_root, sf.rel_path, sf.content)
            try:
                manifest.record(ws_root, sf.rel_path, node_id=node["id"], stage="stub", content=sf.content)
            except (OSError, ValueError):
                pass
            ctx.artifact("code", sf.content, Path(sf.rel_path).name)

        # The adapter owns generated build files (Swift's Package.swift); write
        # them after the stubs so every declared target has sources.
        _prepared, prepare_error = _prepare_workspace(ctx, project, ws_root, adapter)
        if prepare_error:
            _fail_node(ctx.store, node["id"], f"Workspace preparation failed: {prepare_error}")
            return _make_job_result(False, error=f"Workspace preparation failed: {prepare_error}")

        def _run(cmd: str) -> tuple[int, str]:
            # The adapter hands us a shell-quoted string; split it into argv so
            # no shell is involved (run phase: no network).
            return _run_string(ctx, cmd, phase=PHASE_RUN)

        def _run_setup(cmd: str) -> tuple[int, str]:
            # Dependency installation (npm) belongs to the setup phase, where the
            # network is allowed; everything else stays in the run phase.
            return _run_string(ctx, cmd, phase=PHASE_SETUP)

        ok, out = adapter.validate_stub(
            ws_root,
            stub_res.module_import,
            _run,
            executable=py_exe,
            run_setup_cmd=_run_setup,
        )
        if not ok:
            _fail_node(ctx.store, node["id"], f"Contract stub import failed: {out}")
            return _make_job_result(False, error=f"Stub import failed: {out}", output=out)

        if hasattr(ctx.ws, "checkpoint_job"):
            ctx.ws.checkpoint_job()

    ctx.event(
        "build.contract_stub_ready",
        f"Generated contract stubs for {node['name']}",
        data={"files": list(writable), "module": stub_res.module_import},
    )
    return _make_job_result(
        True,
        content_hash=node.get("content_hash"),
        files=list(writable),
        module=stub_res.module_import,
    )
