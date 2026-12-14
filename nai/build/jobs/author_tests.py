"""BLD-3 & BLD-4 ``author_tests`` job handler."""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import stat
from pathlib import Path
from typing import Any

from ... import manifest
from ...exec import PHASE_RUN
from ...langs import knowledge
from ...remote import routing as remote_routing
from ..prompts import get_prompt
from ..structured import (
    AUTHOR_TESTS_SCHEMA,
    StructuredOutputError,
    call_structured_json,
)
from ..traceability import check_traceability
from ._common import (
    _adapter_for,
    _cmd_timeout,
    _command_argv,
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
    _run_argv,
    _safe_rel_test_path,
    _unpack_cmd_result,
    _utc_now,
    _write_via_ws,
)
from .remote import _argv_targets, _remote_target

# ---------------------------------------------------------------------------
# BLD-3 & BLD-4: author_tests
# ---------------------------------------------------------------------------


def _scenario_requirements_for_integration(parent_contract: dict[str, Any] | None) -> list[dict[str, Any]]:
    scenarios = list((parent_contract or {}).get("scenarios") or [])
    reqs: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenarios, 1):
        sid = str(sc.get("id") or f"S{idx}")
        title = str(sc.get("title") or "")
        reqs.append({"id": sid, "text": title, "testable": True})
    return reqs


def handle_author_tests(ctx: Any) -> Any:
    """Author frozen requirement or scenario tests from spec/contract only (BLD-3, BLD-4, BLD-7)."""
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
    tenv, tenv_mgr = _ensure_target_env(ctx, project, ws_root, adapter)

    is_integration = node.get("kind") == "integration"
    if is_integration:
        requirements = _scenario_requirements_for_integration(parent_contract)
    else:
        requirements = list(ctx.store.list_requirements(node["id"]) or [])

    if not requirements:
        requirements = [{"id": "R1", "text": node.get("objective") or node["name"], "testable": True}]

    prompt = get_prompt("author_tests")
    default_test_path = adapter.test_rel(project, node)

    # Never include implementation source; only spec, contract interfaces, and TENV-4/5
    user_payload = {
        "node_name": node["name"],
        "node_kind": node["kind"],
        "suggested_test_path": default_test_path,
        "import_module": adapter.module_import(project, node),
        "objective": node.get("objective") or "",
        "spec_text": node.get("spec_text") or "",
        "requirements": requirements,
        "contract": parent_contract or node.get("contract") or {},
    }
    messages = [
        {"role": "system", "content": prompt.text},
        {
            "role": "user",
            "content": (
                f"{adapter.environment_block(project, ws_root)}\n\n"
                f"{knowledge.block(adapter.id, 'author_tests')}\n\n"
                f"Author {adapter.test_framework} tests for this component/integration node.\n"
                f"Context JSON:\n```json\n{json.dumps(user_payload, indent=2, sort_keys=True)}\n```"
            ).replace("\n\n\n", "\n\n"),
        },
    ]

    def _validate_tests_payload(data: dict[str, Any]) -> list[str]:
        errs: list[str] = []
        rel_path = _safe_rel_test_path(data["file_path"], node, adapter)
        code = data["code"]
        syntax_error = _adapter_for(project, node, ctx.store).check_syntax(code, rel_path)
        if syntax_error:
            errs.append(syntax_error)
            return errs
        trace = check_traceability(requirements, {rel_path: code}, extractor=adapter.extract_test_functions)
        if not trace.passed:
            if trace.missing:
                errs.append(
                    "Missing test functions for requirement/scenario ids: "
                    + ", ".join(trace.missing)
                )
            errs.extend(trace.syntax_errors)
        return errs

    meta = {"job_id": ctx.job["id"], "prompts": [prompt.id]}
    try:
        parsed = call_structured_json(
            ctx.client,
            "reasoner",
            messages,
            AUTHOR_TESTS_SCHEMA,
            validator=_validate_tests_payload,
            tag="author_tests",
            meta=meta,
            max_repairs=3,
        )
    except StructuredOutputError as exc:
        _fail_node(ctx.store, node["id"], str(exc))
        return _make_job_result(False, error=str(exc))

    test_rel = _safe_rel_test_path(parsed["file_path"], node, adapter)
    test_cmd = adapter.test_command(project, node, paths=(test_rel,))
    raw_test_cmd = shlex.join(test_cmd.argv)
    test_argv, test_env = _command_argv(ctx, project, ws_root, adapter, test_cmd)
    test_env = {**adapter.env_overrides(project, ws_root), **test_env}

    # Validate tests RUN and FAIL against the adapter's stubs (BLD-3)
    policy = _path_policy(writable=(test_rel,), readonly=("src/**", ".nai/**"))
    with ctx.ws.job_context(_job_context(node["id"], "author_tests", ctx.job.get("attempt", 1), policy)):
        # Ensure editable if re-authoring
        abs_test = ws_root / test_rel
        if abs_test.exists():
            os.chmod(abs_test, stat.S_IRUSR | stat.S_IWUSR)

        code = parsed["code"]
        for stub_round in range(4):
            ctx.check()
            _write_via_ws(ctx.ws, ws_root, test_rel, code)
            # Regenerate build files after the test file exists so the test
            # target is declared (SwiftPM needs its Sources/Tests directory).
            _prepared, prepare_error = _prepare_workspace(ctx, project, ws_root, adapter)
            if prepare_error:
                _fail_node(ctx.store, node["id"], f"Workspace preparation failed: {prepare_error}")
                return _make_job_result(False, error=f"Workspace preparation failed: {prepare_error}")
            platform = remote_routing.resolved_platform(ctx.store, project, node)
            recipe = adapter.remote_recipe(project, node, "author_tests", platform=platform)
            params = adapter.remote_params(
                project, node, "author_tests",
                targets=tuple(_argv_targets(test_argv, ws_root)), platform=platform,
            )
            remote_tests = _remote_target(ctx, node, "author_tests", recipe, params=params, ws_root=ws_root)
            if remote_tests is not None:
                try:
                    rc, out = _unpack_cmd_result(
                        remote_tests.run(test_argv, timeout=_cmd_timeout(ctx), cancel_event=ctx.cancel_event)
                    )
                finally:
                    remote_tests.close()
            else:
                rc, out = _run_argv(ctx, test_argv, phase=PHASE_RUN, env_overrides=test_env)
            # A real syntax error in the test itself is never an acceptable
            # pre-implementation failure.  BLD-3: a valid failing test must fail
            # *because the stub is not implemented*; assert False / NameError are
            # not acceptable.  BLD-7: integration glue has no contract stub, so a
            # ModuleNotFoundError for exactly the wiring module is the expected
            # pre-implementation state.  Other import failures still go to repair.
            outcome = adapter.parse_result(out, rc, "test")
            expected_module = adapter.module_import(project, node) if is_integration else None
            if rc != 0 and adapter.stub_failure_is_valid(
                outcome, integration=is_integration, expected_module=expected_module
            ):
                break

            if stub_round == 3:
                reason = (
                    "Authored tests passed against NotImplementedError stubs"
                    if rc == 0
                    else f"Authored tests had collection/syntax errors: {out}"
                )
                _fail_node(ctx.store, node["id"], reason)
                return _make_job_result(False, error=reason, output=out)

            repair_msg = (
                "Tests passed against NotImplementedError stubs (exit 0); tests must fail against stubs!"
                if rc == 0
                else f"Tests failed collection/syntax check:\n{out}"
            )
            messages.append({"role": "assistant", "content": json.dumps(parsed)})
            messages.append({"role": "user", "content": repair_msg + "\nReturn corrected JSON."})
            parsed = call_structured_json(
                ctx.client,
                "reasoner",
                messages,
                AUTHOR_TESTS_SCHEMA,
                validator=_validate_tests_payload,
                tag="author_tests_repair",
                meta=meta,
                max_repairs=3,
            )
            code = parsed["code"]
            test_rel = _safe_rel_test_path(parsed["file_path"], node, adapter)

        # Freeze tests: compute sha1, make read-only on disk, record TestRecord & test_command (BLD-3, CORE-3)
        frozen_hash = hashlib.sha1(code.encode("utf-8")).hexdigest()
        if abs_test.exists():
            os.chmod(abs_test, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)

        req_ids = [str(r["id"]) for r in requirements if r.get("testable", True)]
        ctx.store.set_node_test_command(node["id"], raw_test_cmd)
        ctx.store.upsert_test_record(
            node["id"],
            test_rel,
            req_ids,
            frozen_hash,
            last_result="fail",
            last_run_at=_utc_now(),
        )
        ctx.artifact("test", code, Path(test_rel).name)
        try:
            manifest.record(ws_root, test_rel, node_id=node["id"], stage="test", content=code)
        except (OSError, ValueError):
            pass
        if hasattr(ctx.ws, "checkpoint_job"):
            ctx.ws.checkpoint_job()

    ctx.event(
        "build.tests_frozen",
        f"Frozen tests at {test_rel} covering {len(req_ids)} requirements",
        data={"file_path": test_rel, "frozen_hash": frozen_hash, "requirement_ids": req_ids},
    )
    return _make_job_result(
        True,
        file_path=test_rel,
        frozen_hash=frozen_hash,
        requirement_ids=req_ids,
        content_hash=node.get("content_hash"),
    )
