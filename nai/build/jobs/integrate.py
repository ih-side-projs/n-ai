"""BLD-7 ``integrate`` job handler."""

from __future__ import annotations

import json
from typing import Any

from ... import manifest
from ...langs import knowledge
from ..prompts import get_prompt
from ..tenv import TargetEnvManager, parse_target_env
from ..tools_bridge import build_tools_bundle
from ._common import (
    _adapter_for,
    _ensure_running,
    _exec_target,
    _guard_manifest,
    _job_context,
    _make_job_result,
    _node_project,
    _node_workspace,
    _path_policy,
    _record_touched,
)

# ---------------------------------------------------------------------------
# BLD-7: integrate
# ---------------------------------------------------------------------------


def handle_integrate(ctx: Any) -> Any:
    """Assemble and wire child components to pass parent scenario tests (BLD-7, D6)."""
    from nai.build import jobs as _jobs

    ctx.check()
    project = ctx.project
    node = _ensure_running(ctx.store, ctx.node)
    project = _node_project(ctx)
    ws_root = _node_workspace(ctx)
    guard = _guard_manifest(ctx, ws_root)
    if guard is not None:
        return guard
    parent = ctx.store.get_node(node["parent_id"]) if node.get("parent_id") else None
    parent_contract = parent.get("contract") if parent else {}

    adapter = _adapter_for(project, node, ctx.store)
    tenv = parse_target_env(project, ws_root)
    if adapter.needs_target_env():
        TargetEnvManager(_exec_target(ctx)).ensure_env(ws_root, tenv)
    tools_bundle = build_tools_bundle(ctx.store, project, node, ws_root)

    wiring_rel = adapter.source_rel(project, node)
    policy = _path_policy(writable=(wiring_rel,), readonly=("tests/**", ".nai/**"))

    prompt = get_prompt("integrate")
    children = ctx.store.list_nodes(project["id"], parent_id=parent["id"]) if parent else []
    child_summaries = [
        {"name": c["name"], "kind": c["kind"], "status": c["status"], "stub": adapter.source_rel(project, c)}
        for c in children
        if c["id"] != node["id"]
    ]
    task = (
        f"{prompt.text}\n\n"
        f"{adapter.environment_block(project, ws_root)}\n\n"
        f"{knowledge.block(adapter.id, 'integrate')}\n\n"
        f"Parent node: `{(parent or {}).get('name', 'root')}`\n"
        f"Writable integration glue path: `{wiring_rel}`\n"
        f"Children:\n```json\n{json.dumps(child_summaries, indent=2)}\n```\n"
        f"Scenarios:\n```json\n{json.dumps((parent_contract or {}).get('scenarios') or [], indent=2)}\n```"
    ).replace("\n\n\n", "\n\n")

    with ctx.ws.job_context(_job_context(node["id"], "integrate", ctx.job.get("attempt", 1), policy)):
        # D6: ConsultThreads side conversation allowed inside integrate, transcript stored as artifact
        try:
            from nai.consult import ConsultThreads

            consult = ConsultThreads(ctx.client, ctx.ws)
            advice = consult.consult(
                f"integrate_{node['id']}",
                f"Review integration wiring for scenarios: {json.dumps((parent_contract or {}).get('scenarios') or [])}",
            )
            ctx.artifact("log", str(advice), f"integrate_consult_{node['name']}.log")
        except Exception:
            pass

        summary = _jobs._run_coder(ctx, task, [wiring_rel], False, tools_bundle)
        _record_touched(ctx, ws_root, node["id"], "integrate")
        if (ws_root / wiring_rel).is_file():
            try:
                manifest.record(ws_root, wiring_rel, node_id=node["id"], stage="integrate")
            except (OSError, ValueError):
                pass
        if hasattr(ctx.ws, "checkpoint_job"):
            ctx.ws.checkpoint_job()

    return _make_job_result(True, summary=summary, prompt_id=prompt.id, content_hash=node.get("content_hash"))
