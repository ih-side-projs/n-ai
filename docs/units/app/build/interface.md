+++
format_version = 1
id = "nai.app.build"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
interface_source = "code"
hashes = { code = "sha256:19fe5e5e29441d4f52c8cd2efa3c8c4d819d472c6aa68126c1ec44d31a814d8a", doc = "sha256:0cf2549123e218244f8dac939940eaa9d7a35b97a435b68dc46d386232d574ea" }
+++

# Build pipeline: interface

The scheduler calls `register(runner)` once at startup; it registers the job handlers and `plan`. The scheduler then calls `plan(pc)` on every tick. `plan` reads projects, nodes, jobs and events from the store, writes node status transitions and new jobs back to it, and never calls a model itself.

The package `__init__` re-exports the public helpers of the sub-units (`assemble_context_pack`, `generate_contract_stubs`, `check_traceability`, `raise_change_request`, `build_escalation_packet`, `TargetEnvManager`, `plan`, `register`). Job handlers are resolved through `nai.build.jobs`, which stays the monkeypatch seam for `_run_coder`.

```nai-interface kind="python-api"
# nai/build/__init__.py
# re-exports: ContextPack, EscalationPacket, LintResult, StubResult, TargetEnv, TargetEnvError, TargetEnvManager, TraceabilityResult, assemble_context_pack, build_escalation_packet, check_traceability, detect_stale_api, extract_stub_signatures, format_env_block, generate_contract_stubs, load_api_notes, parse_target_env, plan, raise_change_request, redact_escalation_packet, register, resolve_escalation

# nai/build/plugin.py
def plan(pc: Any) -> None: ...
    # Deterministic build planner invoked by the scheduler (SCH-4, BLD-1..12).

def register(runner: Any) -> None: ...
    # Scheduler plugin entry point registering all SS-BUILD job handlers and the planner.

# re-exports: Any, Path, handle_author_tests, handle_contract_stub, handle_diagnose, handle_implement, handle_integrate, handle_review, handle_verify
```

```nai-interface kind="job-kinds" target="nai.build.plugin:register"
author_tests       uses_model=yes  nai.build.jobs.author_tests.handle_author_tests
contract_stub      uses_model=no   nai.build.jobs.contract_stub.handle_contract_stub
diagnose           uses_model=yes  nai.build.jobs.review.handle_diagnose
implement          uses_model=yes  nai.build.jobs.implement.handle_implement
integrate          uses_model=yes  nai.build.jobs.integrate.handle_integrate
review             uses_model=yes  nai.build.jobs.review.handle_review
verify             uses_model=no   nai.build.jobs.verify.handle_verify
planner nai.build.plugin.plan
```
