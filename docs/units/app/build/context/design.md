+++
format_version = 1
id = "nai.app.build.context"
parent = "nai.app.build"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:953a8d280adb1ca10c7227820e0ff37d433e9925c3a3caf6d2e1f7d2c7679ba1", doc = "sha256:cc3bc2b47c2aa205af3f5baa3cc30dd562d3d1ec9c1aa349a3ef75a0e5e75bb8" }
+++

# Context packs, stubs and structured output: design

`assemble_context_pack` (`nai/build/context_pack.py`) renders the fixed section order and joins non-empty sections. `context_pack_max_fraction` (default 0.5) of the coder context is the budget; `fits` is `estimated_tokens <= max_tokens`. The environment block comes from the adapter's `environment_block` when it exists, otherwise `format_env_block`. Language knowledge is selected by job kind, never by the model. When the project has unit docs, an "Enclosing Units" section carries the ancestors' functional and design docs (heading-only docs skipped; an integration node uses its parent unit and includes it), wrapped as data. Entities are filtered to those named by the node's contract `provides`/`consumes` or present in its spec text. Dependency blocks use `adapter.extract_signatures` on the dependency file, falling back to the frozen contract's `provides`.

`stubs.generate_contract_stubs` derives paths from `nai.layout`, emits a dataclass per shared entity, and renders each `provides` entry through `_normalize_def_header` (a valid `signature` string wins; otherwise params/returns or input/output entities are rendered). A component with no `provides` gets a `ping()` placeholder. `validate_stub_imports` runs an import check in the target venv.

`tools_bridge.resolve_node_allowlist` checks project settings `tool_allowlists` by node name, then node kind, then `default_tools`. The bundle contains OpenAI function schemas, a prompt section, and a runner that refuses names outside the allowlist and converts tool exceptions to `ERROR:` strings.

`structured` is a thin re-export of `nai.structured`; only the three build JSON schemas live here.
