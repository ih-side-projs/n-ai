"""BLD-9 ``diagnose`` and BLD-11 ``review`` job handlers."""

from __future__ import annotations

import json
from typing import Any

from ..escalation import raise_change_request
from ..prompts import get_prompt
from ..structured import (
    DIAGNOSE_SCHEMA,
    REVIEW_SCHEMA,
    StructuredOutputError,
    call_structured_json,
)
from ._common import (
    _adapter_for,
    _make_job_result,
    _node_project,
    _node_workspace,
    _parent_contract,
)

# ---------------------------------------------------------------------------
# BLD-9: diagnose
# ---------------------------------------------------------------------------


def handle_diagnose(ctx: Any) -> Any:
    """Diagnose repeated verification failures with reasoner model (BLD-9, D6)."""
    ctx.check()
    project = ctx.project
    node = ctx.node
    project = _node_project(ctx)
    ws_root = _node_workspace(ctx)
    parent_contract = _parent_contract(ctx.store, node)
    adapter = _adapter_for(project, node, ctx.store)

    input_ref = ctx.job.get("input_ref") or {}
    escalated_pass = bool(input_ref.get("escalated_pass", False))
    failure_output = str(input_ref.get("failure_output") or "")

    prompt = get_prompt("diagnose")
    max_tokens = None
    if escalated_pass and ctx.profile is not None and getattr(ctx.profile, "reasoner", None) is not None:
        max_tokens = int(ctx.profile.reasoner.max_tokens)

    # D6: Optional ConsultThreads side conversation in diagnose, transcript saved as artifact
    consult_note = ""
    if ctx.ws is not None:
        try:
            from nai.consult import ConsultThreads

            consult = ConsultThreads(ctx.client, ctx.ws)
            consult_note = consult.consult(
                f"diagnose_{node['id']}",
                f"Inspect failing output for `{node['name']}`:\n{failure_output[:3000]}",
            )
            ctx.artifact("log", str(consult_note), f"diagnose_consult_{node['name']}.log")
        except Exception:
            consult_note = ""

    payload = {
        "node_name": node["name"],
        "objective": node.get("objective") or "",
        "spec_text": node.get("spec_text") or "",
        "contract": parent_contract or {},
        "failure_output": failure_output[:6000],
        "consult_notes": consult_note[:2000],
        "escalated_pass": escalated_pass,
    }
    messages = [
        {"role": "system", "content": prompt.text},
        {
            "role": "user",
            "content": (
                f"{adapter.environment_block(project, ws_root)}\n\n"
                f"Diagnose this failure:\n```json\n{json.dumps(payload, indent=2, sort_keys=True)}\n```"
            ),
        },
    ]

    meta = {"job_id": ctx.job["id"], "prompts": [prompt.id]}
    try:
        diag = call_structured_json(
            ctx.client,
            "reasoner",
            messages,
            DIAGNOSE_SCHEMA,
            max_tokens=max_tokens,
            tag="diagnose_escalated" if escalated_pass else "diagnose",
            meta=meta,
            max_repairs=3,
        )
    except StructuredOutputError as exc:
        return _make_job_result(False, error=str(exc))

    ctx.artifact(
        "report",
        json.dumps(diag, indent=2, sort_keys=True),
        f"diagnosis_{node['name']}_{'escalated' if escalated_pass else 'std'}.json",
    )

    fault_kind = diag["fault_kind"]
    if not escalated_pass:
        if fault_kind == "test":
            # BLD-9: test faults go to BLD-3 after owner approval; escalate so owner approves
            if ctx.store.get_node(node["id"])["status"] == "ready":
                ctx.store.transition_node_status(node["id"], "running", note="Diagnose found test fault")
            if ctx.store.get_node(node["id"])["status"] == "running":
                ctx.store.transition_node_status(node["id"], "failed", note=diag["summary"])
            if ctx.store.get_node(node["id"])["status"] == "failed":
                ctx.store.transition_node_status(node["id"], "escalated", note="Test fault requires owner approval before re-authoring (BLD-9)")
            ctx.event(
                "build.test_reauthor_requested",
                f"Diagnose flagged test fault for {node['name']}: {diag['summary']}",
                level="warning",
                data=diag,
            )
        elif fault_kind in ("contract", "environment"):
            raise_change_request(
                ctx.store,
                project,
                node,
                diag["summary"],
                missing_package=diag.get("missing_package"),
                details=diag,
            )
        elif fault_kind == "spec":
            if ctx.store.get_node(node["id"])["status"] == "ready":
                ctx.store.transition_node_status(node["id"], "running", note="Diagnose found spec fault")
            if ctx.store.get_node(node["id"])["status"] == "running":
                ctx.store.transition_node_status(node["id"], "failed", note=diag["summary"])
            if ctx.store.get_node(node["id"])["status"] == "failed":
                ctx.store.transition_node_status(node["id"], "escalated", note=f"Spec fault: {diag['summary']}")

    return _make_job_result(True, **diag, prompt_id=prompt.id)


# ---------------------------------------------------------------------------
# BLD-11: review (optional)
# ---------------------------------------------------------------------------


def handle_review(ctx: Any) -> Any:
    """Optional post-implementation reasoner review against spec (BLD-11)."""
    ctx.check()
    project = ctx.project
    node = ctx.node
    project = _node_project(ctx)
    ws_root = _node_workspace(ctx)
    adapter = _adapter_for(project, node, ctx.store)
    stub_rel = adapter.source_rel(project, node)
    impl_code = (ws_root / stub_rel).read_text(encoding="utf-8") if (ws_root / stub_rel).is_file() else ""

    prompt = get_prompt("review")
    payload = {
        "node_name": node["name"],
        "spec_text": node.get("spec_text") or "",
        "implementation_path": stub_rel,
        "implementation_code": impl_code,
    }
    messages = [
        {"role": "system", "content": prompt.text},
        {"role": "user", "content": f"{adapter.environment_block(project, ws_root)}\n\n```json\n{json.dumps(payload, indent=2)}\n```"},
    ]

    try:
        rev = call_structured_json(
            ctx.client,
            "reasoner",
            messages,
            REVIEW_SCHEMA,
            tag="review",
            meta={"job_id": ctx.job["id"], "prompts": [prompt.id]},
            max_repairs=3,
        )
    except StructuredOutputError as exc:
        return _make_job_result(False, error=str(exc))

    ctx.artifact("report", json.dumps(rev, indent=2, sort_keys=True), f"review_{node['name']}.json")

    mismatches = list(rev.get("mismatches") or [])
    if not rev.get("approved", True) and mismatches:
        # BLD-11: findings become new failing tests or change requests, never direct edits
        contract_issues = [m for m in mismatches if m.get("kind") == "contract_mismatch"]
        if contract_issues:
            raise_change_request(
                ctx.store,
                project,
                node,
                contract_issues[0]["description"],
                details={"mismatches": contract_issues},
            )
        else:
            ctx.event(
                "build.review_mismatches",
                f"Review found {len(mismatches)} mismatch(es) for {node['name']}",
                level="warning",
                data={"mismatches": mismatches},
            )
            # Re-open for additional test authoring
            if node["status"] == "done":
                ctx.store.transition_node_status(node["id"], "stale", note="Review found spec mismatches (BLD-11)")
                ctx.store.transition_node_status(node["id"], "ready", note="Re-queueing for review test authoring")
            ctx.enqueue("author_tests", "reasoner", input_ref={"review_mismatches": mismatches})

    return _make_job_result(True, **rev, prompt_id=prompt.id)
