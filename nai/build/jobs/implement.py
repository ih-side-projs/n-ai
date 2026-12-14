"""BLD-5 ``implement`` job handler."""

from __future__ import annotations

from typing import Any

from ... import manifest
from ..context_pack import assemble_context_pack
from ..prompts import get_prompt
from ..tenv import TargetEnvManager, parse_target_env
from ..tools_bridge import build_tools_bundle
from ._common import (
    _adapter_for,
    _ensure_running,
    _exec_target,
    _fail_node,
    _guard_manifest,
    _job_context,
    _make_job_result,
    _node_project,
    _node_workspace,
    _parent_contract,
    _path_policy,
    _record_touched,
)
from .remote import _coder_command_policy, _syntax_precheck

# ---------------------------------------------------------------------------
# BLD-5: implement
# ---------------------------------------------------------------------------


def handle_implement(ctx: Any) -> Any:
    """Run Coder loop on a single component with path policy and context pack (BLD-1, BLD-5)."""
    from nai.build import jobs as _jobs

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
    tenv = parse_target_env(project, ws_root)
    if adapter.needs_target_env():
        TargetEnvManager(_exec_target(ctx)).ensure_env(ws_root, tenv)
    tools_bundle = build_tools_bundle(ctx.store, project, node, ws_root)

    coder_ctx = 32768
    if ctx.profile is not None and getattr(ctx.profile, "coder", None) is not None:
        coder_ctx = int(ctx.profile.coder.ctx)

    pack = assemble_context_pack(
        ctx.store,
        project,
        node,
        tenv,
        coder_ctx,
        parent_contract=parent_contract,
        workspace_root=ws_root,
        tools_section=tools_bundle.context_section,
        job_kind="implement",
    )
    ctx.artifact("report", pack.text, f"context_pack_{node['name']}_implement.md")

    if not pack.fits:
        msg = (
            f"Context pack for {node['name']} ({pack.estimated_tokens} tokens) exceeds "
            f"budget ({pack.max_tokens} tokens); node needs further decomposition (BLD-1)."
        )
        ctx.event(
            "build.needs_decomposition",
            msg,
            level="warning",
            data={"estimated_tokens": pack.estimated_tokens, "max_tokens": pack.max_tokens},
        )
        _fail_node(ctx.store, node["id"], msg, data={"needs_decomposition": True})
        return _make_job_result(False, error=msg, needs_decomposition=True)

    # Path policy: node may write ONLY its own source files; tests & .nai are strictly read-only
    stub_rel = adapter.source_rel(project, node)
    writable = adapter.writable_globs(project, node)
    readonly = adapter.protected_globs(project)
    policy = _path_policy(writable=writable, readonly=readonly)

    input_ref = ctx.job.get("input_ref") or {}
    retry_feedback = input_ref.get("retry_feedback") or ""
    diag_brief = input_ref.get("revised_brief") or ""

    prompt = get_prompt("implement")
    task_parts = [prompt.text, pack.text, f"Target writable file: `{stub_rel}`."]
    if diag_brief:
        task_parts.append(f"## Diagnostic Brief (BLD-9)\n{diag_brief}")
    if retry_feedback:
        task_parts.append(f"## Previous Failure & Lint Findings\n{retry_feedback}")
    task = "\n\n".join(task_parts)

    context_files = [stub_rel]
    for tr in ctx.store.list_test_records(node["id"]):
        if tr.get("file_path"):
            context_files.append(tr["file_path"])

    allow_bash, _macos_remote = _coder_command_policy(ctx, node)

    with ctx.ws.job_context(
        _job_context(node["id"], "implement", ctx.job.get("attempt", 1), policy)
    ):
        before_hashes = ctx.ws.protected_hashes(policy) if hasattr(ctx.ws, "protected_hashes") else {}
        summary = _jobs._run_coder(ctx, task, context_files, allow_bash, tools_bundle)
        after_hashes = ctx.ws.protected_hashes(policy) if hasattr(ctx.ws, "protected_hashes") else {}

        if before_hashes != after_hashes:
            msg = f"Protected read-only files modified during implement job for {node['name']}"
            ctx.event("build.protected_tamper", msg, level="error")
            _fail_node(ctx.store, node["id"], msg)
            return _make_job_result(False, error=msg)

        # Cheap adapter syntax check before a full build (Python: ast, Swift:
        # `swiftc -parse` when a toolchain is installed).
        syntax_problem = _syntax_precheck(ws_root, writable, adapter)
        if syntax_problem:
            msg = f"Syntax pre-check failed: {syntax_problem}"
            ctx.event("build.syntax_precheck_failed", msg, level="warning")
            return _make_job_result(False, error=msg, output=syntax_problem)

        if hasattr(ctx.ws, "checkpoint_job"):
            ctx.ws.checkpoint_job()

    _record_touched(ctx, ws_root, node["id"], "implement")
    try:
        if (ws_root / stub_rel).is_file():
            manifest.record(ws_root, stub_rel, node_id=node["id"], stage="implement")
    except (OSError, ValueError):
        pass
    ctx.event("build.implemented", f"Implementation step finished for {node['name']}")
    # The runner counts attempts at job start; direct handler callers (tests and
    # legacy integrations without a runner) need the handler to record it.
    store_proxy_type = type(ctx.store).__name__
    if store_proxy_type != "StoreProxy":
        ctx.store.increment_node_attempts(node["id"], 1)
    return _make_job_result(True, summary=summary, writable=list(writable), prompt_id=prompt.id, content_hash=node.get("content_hash"))
