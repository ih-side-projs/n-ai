+++
format_version = 1
id = "nai.app.build.context"
parent = "nai.app.build"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.build.tenv", "nai.app.core.layout", "nai.app.core.llm", "nai.app.docs", "nai.app.langs.base", "nai.app.tools"]
interface_source = "code"
hashes = { code = "sha256:953a8d280adb1ca10c7227820e0ff37d433e9925c3a3caf6d2e1f7d2c7679ba1", doc = "sha256:9d05ce33c1534d2adf79ba5d330f00eb02f350272249610b1bab9e2dd37c35e1" }
+++

# Context packs, stubs and structured output: interface

`assemble_context_pack(store, project, node, tenv, coder_ctx_limit, ...)` is called by the implement handler and returns a `ContextPack` whose `text`, sections and `fits` flag drive the model call. `generate_contract_stubs`, `extract_stub_signatures` and `validate_stub_imports` are used by the contract-stub job and by adapters that delegate to them. `build_tools_bundle` returns the schemas, prompt section and runner for the coder.

The pack reads the store (dependency nodes), the language knowledge and registry, and `build.tenv`; it writes nothing. The tools bundle reads `store.list_tool_defs` and the `nai.tools` registry; tool calls flow back through the supplied runner.

```nai-interface kind="python-api"
# nai/build/context_pack.py
@dataclass(frozen=True)
class ContextPack:
    text: str
    estimated_tokens: int
    max_tokens: int
    fits: bool
    sections: dict[str, str]

def assemble_context_pack(store: Any, project: dict[str, Any], node: dict[str, Any], tenv: TargetEnv, coder_ctx_limit: int, *, parent_contract: dict[str, Any] | None=None, workspace_root: Path | None=None, tools_section: str='', job_kind: str | None=None) -> ContextPack: ...
    # Assemble deterministic context pack for a build job and enforce context cap (BLD-1).

# re-exports: Any, Path, TargetEnv, dataclass, estimate_tokens, knowledge, load_api_notes, registry

# nai/build/stubs.py
@dataclass(frozen=True)
class StubFile:
    rel_path: str
    content: str

@dataclass(frozen=True)
class StubResult:
    files: list[StubFile]
    module_import: str
    package_name: str

def slugify_module(name: str) -> str: ...
    # Convert a hyphenated node/project name into a valid Python identifier.

def project_package_name(project: dict[str, Any]) -> str: ...

def node_stub_rel_path(project: dict[str, Any], node: dict[str, Any]) -> str: ...

def entities_rel_path(project: dict[str, Any]) -> str: ...

def generate_contract_stubs(project: dict[str, Any], node: dict[str, Any], parent_contract: dict[str, Any] | None) -> StubResult: ...
    # Generate deterministic Python contract stub files for a component node (BLD-2).

def extract_stub_signatures(source: str) -> str: ...
    # Extract ONLY signatures, class definitions, and docstrings from Python source (BLD-1).

def validate_stub_imports(workspace_root: Path, module_import: str, run_cmd: Any, python_exe: str | None=None) -> tuple[bool, str]: ...
    # Check generated stubs compile and import cleanly (BLD-2).

# re-exports: Any, Path, dataclass, layout

# nai/build/structured.py
# re-exports: AUTHOR_TESTS_SCHEMA, DIAGNOSE_SCHEMA, REVIEW_SCHEMA, StructuredOutputError, call_structured_json, json_schema_format, validate_json_schema

# nai/build/tools_bridge.py
@dataclass(frozen=True)
class AllowedToolsBundle:
    allowlist: tuple[str, ...]
    openai_tools: list[dict[str, Any]]
    tool_runner: Callable[[str, dict[str, Any]], str]
    context_section: str

def resolve_node_allowlist(project: dict[str, Any], node: dict[str, Any]) -> tuple[str, ...]: ...
    # Determine tool allowlist for a node from project/node settings (TLS-3).

def build_tools_bundle(store: Any, project: dict[str, Any], node: dict[str, Any], workspace_root: Path | None=None) -> AllowedToolsBundle: ...
    # Load only allowlisted tools and enforce allowlist + ERROR: contract on execution (TLS-3, X3).

# re-exports: Any, Callable, Path, dataclass
```
