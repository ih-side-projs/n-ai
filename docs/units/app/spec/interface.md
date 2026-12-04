+++
format_version = 1
id = "nai.app.spec"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.layout", "nai.app.core.llm", "nai.app.docs", "nai.app.langs.base", "nai.app.sched"]
interface_source = "code"
hashes = { code = "sha256:de0f0636ddb1260f575fb79e6a2d062621093040f2c196c6d86b2f1fa6b9f304", doc = "sha256:a02ba73e271fa5e17b6e419cf80561e31b821421757119a2b730e6324b079c5f" }
+++

# Spec pipeline: interface

Exposes `register(runner)` (the job kinds and planner), the job handlers, the checkers (`check_interfaces`,
`lint_spec`, `check_platforms`), prompt and schema loaders, and `node_platform`. Uses the scheduler for
`JobResult` and `RunContext`, the layout for spec/contract files, the LLM config for size limits, and the
language registry/support/selection modules.

Data flows: queued jobs enter through the scheduler; each handler calls the model through `RunContext`,
then writes nodes, contracts, specs and requirements to the store and the workspace. The planner reads
node status and job rows and creates follow-up jobs.

```nai-interface kind="python-api"
# nai/spec/__init__.py
# re-exports: register

# nai/spec/checkers.py
@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    severity: str
    code: str
    message: str

def check_platforms(contract: dict[str, Any]) -> list[Finding]: ...
    # SPEC3_PLATFORM: portable components may not consume macOS-only components.

def check_interfaces(contract: dict[str, Any]) -> list[Finding]: ...

def lint_spec(spec_text: str, contract: dict[str, Any] | None=None, filepath: str='spec.md') -> list[Finding]: ...
    # Lint a component spec markdown (SPEC-4).

def lint_spec_file(path: Path, contract: dict[str, Any] | None=None) -> list[Finding]: ...

# re-exports: Any, DEFAULT_PLATFORM, PLATFORMS, PORTABLE_PLATFORMS, Path, dataclass

# nai/spec/jobs.py
def ensure_component_children(store: Any, project_id: str, root_id: str, component_map: dict[str, Any]) -> tuple[list[str], list[str]]: ...
    # Create missing child nodes from a component map, resolving names to node IDs.

def handle_decompose(ctx: Any) -> Any: ...

def handle_select_map(ctx: Any) -> Any: ...

def handle_interfaces(ctx: Any) -> Any: ...

def handle_check_interfaces(ctx: Any) -> Any: ...

def handle_component_spec(ctx: Any) -> Any: ...

def handle_lint(ctx: Any) -> Any: ...

def handle_reconcile(ctx: Any) -> Any: ...

def handle_intake(ctx: Any) -> Any: ...
    # Act as a product manager: ask focused questions, then hand off to design.

def handle_clarify(ctx: Any) -> Any: ...

# re-exports: Any, CHECK_INTERFACES, CHECK_INTERFACES_SCHEMA, CLARIFY, CLARIFY_SCHEMA, COMPONENT_SPEC, COMPONENT_SPEC_SCHEMA, DECOMPOSE, DECOMPOSE_SCHEMA, INTAKE, INTAKE_SCHEMA, INTERFACES, INTERFACES_SCHEMA, Path, RECONCILE, RECONCILE_SCHEMA, SELECT_MAP, SELECT_MAP_SCHEMA, check_interfaces, get_prompt, language_registry, language_support, layout, lint_spec, manifest, selection

# nai/spec/platforms.py
def node_platform(store: Any, node: dict[str, Any] | None) -> str: ...
    # Return the platform a node builds for (``any`` when unknown).

# re-exports: DEFAULT_PLATFORM, PLATFORMS, PORTABLE_PLATFORMS

# nai/spec/plugin.py
def register(runner: Any) -> None: ...

def plan(pc: Any) -> None: ...
    # Plan spec jobs for the ONE project in pc (runner calls once per project).

# re-exports: Any, ensure_component_children, handle_check_interfaces, handle_clarify, handle_component_spec, handle_decompose, handle_intake, handle_interfaces, handle_lint, handle_reconcile, handle_select_map

# nai/spec/prompts.py
@dataclass(frozen=True)
class SpecPrompt:
    name: str
    version: int
    text: str
    @property
    def id(self) -> str: ...

def get_prompt(name: str) -> SpecPrompt: ...
    # Resolve a spec prompt via the SS-CORE promptstore if registered, else local file (X10).

# re-exports: Path, dataclass

# nai/spec/schemas.py
def supported_language_ids() -> list[str]: ...
    # Language ids the contract schema accepts, derived from the registry.

def load_schema(name: str) -> dict[str, Any]: ...

def get_schema(name: str) -> dict[str, Any]: ...

def write_schemas_to_disk() -> None: ...
    # Generate schemas/*.json from this module (explicit only, not at import time).

# re-exports: Any, PLATFORMS, Path

# nai/spec/structured.py
# re-exports: ConstraintRejected, StructuredOutputError, call_structured_json, classify_constraint_error, json_schema_format, validate_json_schema
```

```nai-interface kind="job-kinds" target="nai.spec.plugin:register"
check_interfaces   uses_model=yes  nai.spec.jobs.handle_check_interfaces
clarify            uses_model=yes  nai.spec.jobs.handle_clarify
component_spec     uses_model=yes  nai.spec.jobs.handle_component_spec
decompose          uses_model=yes  nai.spec.jobs.handle_decompose
intake             uses_model=yes  nai.spec.jobs.handle_intake
interfaces         uses_model=yes  nai.spec.jobs.handle_interfaces
lint               uses_model=no   nai.spec.jobs.handle_lint
reconcile          uses_model=yes  nai.spec.jobs.handle_reconcile
select_map         uses_model=yes  nai.spec.jobs.handle_select_map
planner nai.spec.plugin.plan
```

```nai-interface kind="json-schema" target="nai/spec/schemas/*.json"
nai/spec/schemas/check_interfaces.json  sha256:d2503d8a447f4261
  properties: all_verified, gaps
  required: all_verified, gaps
nai/spec/schemas/clarify.json  sha256:c36b106b4cd088c3
  properties: questions
  required: questions
nai/spec/schemas/component_spec.json  sha256:c02e9883d53bf38d
  properties: dependencies, edge_cases, example, requirements, spec_markdown
  required: edge_cases, example, requirements, spec_markdown
nai/spec/schemas/contract.json  sha256:5e0fa08704b87043
  properties: components, entities, language, scenarios
  required: components, entities, scenarios
nai/spec/schemas/decompose.json  sha256:42e00713eab9cbf7
  properties: applications, components, external_inputs, external_outputs, shared_entities
  required: components, external_inputs, external_outputs, shared_entities
nai/spec/schemas/intake.json  sha256:43502ba2c236ff21
  properties: guardrails, questions, readiness_summary, ready_for_design, refined_brief
  required: guardrails, questions, readiness_summary, ready_for_design, refined_brief
nai/spec/schemas/interfaces.json  sha256:99704b6104e7649d
  properties: contract
  required: contract
nai/spec/schemas/reconcile.json  sha256:c29f635fc1d10ca1
  properties: findings
  required: findings
nai/spec/schemas/select_map.json  sha256:c9448d792be416c7
  properties: merged_map, rationale, selected_index
  required: merged_map, rationale, selected_index
```
