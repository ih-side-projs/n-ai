+++
format_version = 1
id = "nai.app.build.jobs"
parent = "nai.app.build"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.build.context", "nai.app.build.quality", "nai.app.build.tenv", "nai.app.core.agents", "nai.app.core.layout", "nai.app.core.llm", "nai.app.core.workspace", "nai.app.exec", "nai.app.langs.base", "nai.app.remote", "nai.app.sched"]
interface_source = "code"
hashes = { code = "sha256:90f942162cb533722a4e255a8327cd6105a0562a74b0302a9b046c175d812670", doc = "sha256:84eba93fd34611a5d365e436edbf234843f14d36c004ff67f2b4b343928b7240" }
+++

# Build job handlers: interface

The scheduler invokes the seven `handle_*` functions with a job context; each returns a `JobResult` and, as side effects, writes files through the workspace and records store rows and events. `nai/build/jobs/__init__.py` re-exports them and the historical private helpers, and is the `_run_coder` monkeypatch seam used by `implement` and `integrate`.

Data flows inward from `build.context` (packs, schemas), `build.tenv` (environment and lint), `build.quality` (traceability, change requests), `langs.base` (layout, commands, parsing), `core.workspace` and `exec` (file writes and commands), `remote` (worker routing) and `sched` (job context). Prompts are read through `build.prompts.get_prompt`.

```nai-interface kind="python-api"
# nai/build/jobs/__init__.py
# re-exports: AUTHOR_TESTS_SCHEMA, Any, DIAGNOSE_SCHEMA, LintResult, Outcome, PHASE_RUN, PHASE_SETUP, Path, REVIEW_SCHEMA, RemoteTarget, StructuredOutputError, TargetEnv, TargetEnvManager, assemble_context_pack, build_tools_bundle, call_structured_json, check_traceability, datetime, default_snapshot_dir, detect_stale_api, get_prompt, handle_author_tests, handle_contract_stub, handle_diagnose, handle_implement, handle_integrate, handle_review, handle_verify, knowledge, layout, manifest, needs_shell, parse_target_env, paths, raise_change_request, remote_routing, selection, shell_argv, spec_for, timezone

# nai/build/jobs/author_tests.py
def handle_author_tests(ctx: Any) -> Any: ...
    # Author frozen requirement or scenario tests from spec/contract only (BLD-3, BLD-4, BLD-7).

# re-exports: AUTHOR_TESTS_SCHEMA, Any, PHASE_RUN, Path, StructuredOutputError, call_structured_json, check_traceability, get_prompt, knowledge, manifest, remote_routing

# nai/build/jobs/coder.py
# re-exports: Any

# nai/build/jobs/contract_stub.py
def handle_contract_stub(ctx: Any) -> Any: ...
    # Generate and validate importable contract stubs from frozen parent contract (BLD-2).

# re-exports: Any, PHASE_RUN, PHASE_SETUP, Path, manifest

# nai/build/jobs/implement.py
def handle_implement(ctx: Any) -> Any: ...
    # Run Coder loop on a single component with path policy and context pack (BLD-1, BLD-5).

# re-exports: Any, TargetEnvManager, assemble_context_pack, build_tools_bundle, get_prompt, manifest, parse_target_env

# nai/build/jobs/integrate.py
def handle_integrate(ctx: Any) -> Any: ...
    # Assemble and wire child components to pass parent scenario tests (BLD-7, D6).

# re-exports: Any, TargetEnvManager, build_tools_bundle, get_prompt, knowledge, manifest, parse_target_env

# nai/build/jobs/remote.py
# re-exports: Any, Path, RemoteTarget, default_snapshot_dir, remote_routing, spec_for

# nai/build/jobs/review.py
def handle_diagnose(ctx: Any) -> Any: ...
    # Diagnose repeated verification failures with reasoner model (BLD-9, D6).

def handle_review(ctx: Any) -> Any: ...
    # Optional post-implementation reasoner review against spec (BLD-11).

# re-exports: Any, DIAGNOSE_SCHEMA, REVIEW_SCHEMA, StructuredOutputError, call_structured_json, get_prompt, raise_change_request

# nai/build/jobs/verify.py
def handle_verify(ctx: Any) -> Any: ...
    # Verify tests, gate, frozen test hashes, traceability, lint gate, and stale APIs (BLD-6, TENV-2/3/6).

# re-exports: Any, Outcome, PHASE_RUN, Path, TargetEnv, TargetEnvManager, check_traceability, detect_stale_api, parse_target_env, remote_routing

# nai/build/prompts.py
@dataclass(frozen=True)
class BuildPrompt:
    name: str
    version: int
    text: str
    @property
    def id(self) -> str: ...

def get_prompt(name: str) -> BuildPrompt: ...
    # Resolve a build prompt via the SS-CORE promptstore if registered, else local file (X10).

# re-exports: Path, dataclass
```
