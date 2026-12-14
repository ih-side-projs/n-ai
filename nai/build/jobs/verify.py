"""BLD-6 & BLD-12 ``verify`` job handler."""

from __future__ import annotations

import hashlib
import shlex
from pathlib import Path
from typing import Any

from ...exec import PHASE_RUN
from ...langs.base import Outcome
from ...remote import routing as remote_routing
from ..tenv import (
    TargetEnv,
    TargetEnvManager,
    detect_stale_api,
    parse_target_env,
)
from ..traceability import check_traceability
from ._common import (
    _adapter_for,
    _cmd_timeout,
    _command_argv,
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
    _run_lint_gate,
    _unpack_cmd_result,
    _utc_now,
)
from .author_tests import _scenario_requirements_for_integration
from .remote import _argv_targets, _remote_target

# ---------------------------------------------------------------------------
# BLD-6 & BLD-12: verify
# ---------------------------------------------------------------------------


def _run_final_acceptance(
    ctx: Any, ws_root: Path, tenv: TargetEnv, tenv_mgr: TargetEnvManager, adapter: Any
) -> tuple[bool, str]:
    """Run project-wide `--test-cmd` list after root integration passes (BLD-12)."""
    settings = (ctx.project or {}).get("settings") or {}
    test_cmds = list(settings.get("test_cmds") or [])
    if not test_cmds:
        return True, ""

    for cmd in test_cmds:
        argv, env = _command_argv(ctx, ctx.project, ws_root, adapter, str(cmd))
        rc, out = _run_argv(ctx, argv, phase=PHASE_RUN, env_overrides=env)
        if rc != 0:
            return False, f"Project acceptance command failed `{cmd}`:\n{out}"
    return True, "All project acceptance commands passed."


def handle_verify(ctx: Any) -> Any:
    """Verify tests, gate, frozen test hashes, traceability, lint gate, and stale APIs (BLD-6, TENV-2/3/6)."""
    ctx.check()
    project = ctx.project
    node = ctx.node
    project = _node_project(ctx)
    ws_root = _node_workspace(ctx)
    guard = _guard_manifest(ctx, ws_root)
    if guard is not None:
        return guard

    if node["status"] == "ready":
        ctx.store.transition_node_status(node["id"], "running", note="Verify starting")
        node = ctx.store.get_node(node["id"]) or node
    if node["status"] == "running":
        ctx.store.transition_node_status(node["id"], "verifying", note="Entering verification gate")
        node = ctx.store.get_node(node["id"]) or node

    adapter = _adapter_for(project, node, ctx.store)
    tenv, tenv_mgr = _ensure_target_env(ctx, project, ws_root, adapter)
    if tenv is None:  # Swift and other host-toolchain adapters
        tenv = parse_target_env(project, ws_root)
    test_records = list(ctx.store.list_test_records(node["id"]) or [])
    test_cmd = None
    raw_test_cmd = node.get("test_command")
    if not raw_test_cmd and test_records:
        test_cmd = adapter.test_command(
            project, node, paths=tuple(tr["file_path"] for tr in test_records)
        )
        raw_test_cmd = shlex.join(test_cmd.argv)
    if not raw_test_cmd:
        _fail_node(ctx.store, node["id"], "No test_command or frozen TestRecord found")
        return _make_job_result(False, error="No test_command configured")

    # 1. Check frozen test hashes unchanged (BLD-6)
    test_sources: dict[str, str] = {}
    for tr in test_records:
        fp = ws_root / tr["file_path"]
        if not fp.is_file():
            reason = f"Frozen test file missing: {tr['file_path']}"
            ctx.store.upsert_test_record(
                node["id"], tr["file_path"], tr["requirement_ids"], tr["frozen_hash"],
                last_result="error", last_run_at=_utc_now(),
            )
            _fail_node(ctx.store, node["id"], reason)
            return _make_job_result(False, error=reason)
        content = fp.read_text(encoding="utf-8")
        actual_hash = hashlib.sha1(content.encode("utf-8")).hexdigest()
        if actual_hash != tr["frozen_hash"]:
            reason = f"Frozen test hash mismatch on {tr['file_path']}"
            ctx.store.upsert_test_record(
                node["id"], tr["file_path"], tr["requirement_ids"], tr["frozen_hash"],
                last_result="error", last_run_at=_utc_now(),
            )
            _fail_node(ctx.store, node["id"], reason)
            return _make_job_result(False, error=reason)
        test_sources[tr["file_path"]] = content

    # 2. Traceability check (BLD-4, BLD-6)
    if node.get("kind") == "integration":
        reqs = _scenario_requirements_for_integration(_parent_contract(ctx.store, node))
    else:
        reqs = list(ctx.store.list_requirements(node["id"]) or [])
    if reqs and test_sources:
        trace = check_traceability(reqs, test_sources, extractor=adapter.extract_test_functions)
        if not trace.passed:
            reason = f"Traceability check failed; missing requirement tests: {', '.join(trace.missing)}"
            _fail_node(ctx.store, node["id"], reason)
            return _make_job_result(False, error=reason, missing_requirements=trace.missing)

    # 3. Run test_command inside target env with -W error::DeprecationWarning (TENV-2, CORE-4)
    test_argv, test_env = _command_argv(
        ctx, project, ws_root, adapter, test_cmd if test_cmd is not None else raw_test_cmd
    )
    test_env = {**adapter.env_overrides(project, ws_root), **test_env}
    effective_cmd = shlex.join(test_argv)
    policy = _path_policy(writable=(), readonly=("src/**", "tests/**", ".nai/**"))

    platform = remote_routing.resolved_platform(ctx.store, project, node)
    verify_recipe = adapter.remote_recipe(project, node, "verify", platform=platform)
    verify_params = adapter.remote_params(
        project, node, "verify",
        targets=tuple(_argv_targets(test_argv, ws_root)), platform=platform,
    )
    # Remote routing (Prompt 5): a macos node verifies on a worker.
    remote_verify = _remote_target(ctx, node, "verify", verify_recipe, params=verify_params, ws_root=ws_root)

    def _lint_runner(argv: list[str]) -> tuple[int, str]:
        if remote_verify is None:
            return _run_argv(ctx, argv, phase=PHASE_RUN)
        lint_recipe = adapter.remote_recipe(project, node, "lint", platform=platform)
        lint_params = adapter.remote_params(
            project, node, "lint", targets=tuple(_argv_targets(argv, ws_root)), platform=platform,
        )
        lint_target = _remote_target(ctx, node, "verify", lint_recipe, params=lint_params, ws_root=ws_root)
        if lint_target is None:  # pragma: no cover - routing is stable within a job
            return _run_argv(ctx, argv, phase=PHASE_RUN)
        try:
            return _unpack_cmd_result(
                lint_target.run(argv, timeout=_cmd_timeout(ctx), cancel_event=ctx.cancel_event)
            )
        finally:
            lint_target.close()

    with ctx.ws.job_context(
        _job_context(node["id"], "verify", ctx.job.get("attempt", 1), policy, test_command=effective_cmd)
    ):
        # The adapter regenerates the build files it owns before any command runs.
        _prepared, prepare_error = _prepare_workspace(ctx, project, ws_root, adapter)
        if prepare_error:
            _fail_node(ctx.store, node["id"], f"Workspace preparation failed: {prepare_error}")
            return _make_job_result(False, error=f"Workspace preparation failed: {prepare_error}")
        if remote_verify is not None:
            # A worker run *is* the verification; the local gate cannot match a
            # command it never saw, so the exit code and output decide.
            rc, test_out = _unpack_cmd_result(
                remote_verify.run(test_argv, timeout=_cmd_timeout(ctx), cancel_event=ctx.cancel_event)
            )
            gate_problem = None
        else:
            rc, test_out = _run_argv(ctx, test_argv, phase=PHASE_RUN, env_overrides=test_env)
            gate_problem = ctx.ws.verification_problem() if hasattr(ctx.ws, "verification_problem") else None

        # 4. Lint & type-check gate (TENV-3)
        lint_targets: list[str] = []
        stub_rel = adapter.source_rel(project, node)
        if (ws_root / stub_rel).exists():
            lint_targets.append(stub_rel)
        lint_res = _run_lint_gate(ctx, project, ws_root, node, adapter, tenv, tenv_mgr, lint_targets, _lint_runner)
    if remote_verify is not None:
        remote_verify.close()

    combined_output = test_out
    if lint_res.raw_output:
        combined_output = f"{test_out}\n\n{lint_res.raw_output}".strip()

    # A run that executed no tests is not a pass, whatever the exit code
    # (`swift test` exits 0 when a filter matches nothing).
    test_outcome = adapter.parse_result(test_out, rc, "test")
    no_tests = test_outcome.outcome is Outcome.NO_TESTS

    # TENV-6: staleness tracking for ImportError / AttributeError / DeprecationWarning
    for stale_hit in detect_stale_api(combined_output, tenv):
        ctx.event(
            "build.stale_api",
            f"Stale API signal for package {stale_hit['package']}: {stale_hit['kind']}",
            level="warning",
            data={"stale_api": stale_hit["package"], **stale_hit},
        )

    passed = (rc == 0) and (gate_problem is None) and lint_res.passed and not no_tests
    last_result = "pass" if passed else "fail"
    now = _utc_now()
    for tr in test_records:
        ctx.store.upsert_test_record(
            node["id"],
            tr["file_path"],
            tr["requirement_ids"],
            tr["frozen_hash"],
            last_result=last_result,
            last_run_at=now,
        )

    if not passed:
        failure_parts: list[str] = []
        if rc != 0:
            failure_parts.append(f"Tests exited {rc}:\n{test_out}")
        elif no_tests:
            failure_parts.append(f"No tests ran:\n{test_out}")
        if gate_problem is not None:
            failure_parts.append(f"Verification gate failed: {gate_problem}")
        if not lint_res.passed:
            failure_parts.append("Lint gate findings:\n" + "\n".join(lint_res.findings))
        full_err = "\n\n".join(failure_parts)
        ctx.artifact("log", full_err, f"verify_fail_{node['name']}.log")
        _fail_node(ctx.store, node["id"], "Verification failed", data={"output": full_err[:4000]})
        return _make_job_result(
            False,
            error="Verification failed",
            output=full_err,
            lint_findings=lint_res.findings,
        )

    # BLD-12: If this is the root's integration node, run final project acceptance commands
    if node.get("kind") == "integration" and node.get("parent_id"):
        parent = ctx.store.get_node(node["parent_id"])
        if parent is not None and parent.get("parent_id") is None:
            acc_ok, acc_msg = _run_final_acceptance(ctx, ws_root, tenv, tenv_mgr, adapter)
            if not acc_ok:
                ctx.artifact("log", acc_msg, f"final_acceptance_fail_{node['name']}.log")
                _fail_node(ctx.store, node["id"], acc_msg)
                return _make_job_result(False, error=acc_msg, output=acc_msg)
            ctx.store.transition_node_status(node["id"], "done", note="Root integration & final acceptance passed")
            if parent["status"] in ("approved", "ready"):
                ctx.store.transition_node_status(parent["id"], "running", note="Finalizing root")
                ctx.store.transition_node_status(parent["id"], "verifying", note="Root verified by integration")
            if ctx.store.get_node(parent["id"])["status"] in ("running", "verifying"):
                ctx.store.transition_node_status(parent["id"], "done", note="Project final acceptance passed (BLD-12)")
            if hasattr(ctx.store, "update_project_status"):
                ctx.store.update_project_status(project["id"], "done")
            if hasattr(ctx.ws, "checkpoint_job"):
                try:
                    ctx.ws.checkpoint_job(node["id"], "done", ctx.job.get("attempt", 1))
                except TypeError:
                    ctx.ws.checkpoint_job()
            ctx.event("project.done", f"Project {project['name']} passed final acceptance (BLD-12)")
            return _make_job_result(True, output=test_out, final_acceptance=True)

    ctx.store.transition_node_status(node["id"], "done", note="Verification passed (BLD-6)")
    if hasattr(ctx.ws, "checkpoint_job"):
        try:
            ctx.ws.checkpoint_job(node["id"], "done", ctx.job.get("attempt", 1))
        except TypeError:
            ctx.ws.checkpoint_job()
    ctx.event("build.verified", f"Verification passed for {node['name']}")
    return _make_job_result(True, output=test_out)
