+++
format_version = 1
id = "nai.app.langs.base"
parent = "nai.app.langs"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.exec"]
interface_source = "code"
hashes = { code = "sha256:d8656599db675dcf3ade7172a07821eddd0832b6f636d0ed663ab207e08c943e", doc = "sha256:311f1fec64b4e5a79a8dc79a3b7b4a6c08b0803300bb800cc3682171097f328b" }
+++

# Adapter protocol, registry and support: interface

`LanguageAdapter` is the surface every other unit programs against: the build handlers call its layout, stub, command, environment, remote and result methods; adapters return the shared `Outcome`, `ParseResult`, `StubResult` and `Command` types. `registry` and `selection` resolve an adapter from project and node records; `support` reports which languages are usable and renders the supported-languages prompt block.

Data flows in from project settings, node records and frozen contracts; adapters return paths, commands and parsed results, and only `prepare_workspace` writes generated build files. The toolchain `probe` reads the machine or a worker root and returns installed tool versions.

```nai-interface kind="python-api" target="nai/langs/base.py::LanguageAdapter,nai/langs/registry.py,nai/langs/support.py"
# nai/langs/base.py::LanguageAdapter
@runtime_checkable
class LanguageAdapter(Protocol):
    # Everything the pipeline needs to know about one language.
    id: str
    display_name: str
    test_framework: str
    extensions: tuple[str, ...]
    stub_marker: str
    stack_hint: str
    style_guide: str
    toolchain: tuple[ToolCheck, ...]
    def package_name(self, project: dict[str, Any]) -> str: ...
    def module_import(self, project: dict[str, Any], node: dict[str, Any]) -> str: ...
    def source_rel(self, project: dict[str, Any], node: dict[str, Any]) -> str: ...
    def test_rel(self, project: dict[str, Any], node: dict[str, Any]) -> str: ...
    def entities_rel(self, project: dict[str, Any]) -> str: ...
    def normalize_test_path(self, raw_path: str, node: dict[str, Any]) -> str: ...
    def check_syntax(self, code: str, filename: str) -> str | None: ...
    def protected_globs(self, project: dict[str, Any]) -> tuple[str, ...]: ...
    def writable_globs(self, project: dict[str, Any], node: dict[str, Any]) -> tuple[str, ...]: ...
    def snapshot_ignore(self) -> tuple[str, ...]: ...
    def cache_dirs(self) -> tuple[str, ...]: ...
    def render_stub(self, project: dict[str, Any], node: dict[str, Any], contract: dict[str, Any] | None) -> StubResult: ...
    def validate_stub(self, workspace_root: Path, module_import: str, run_cmd: Any, *, executable: str | None=None, run_setup_cmd: Any | None=None) -> tuple[bool, str]: ...
    def extract_signatures(self, source: str) -> str: ...
    def setup_commands(self, project: dict[str, Any], workspace_root: Path) -> tuple[Command, ...]: ...
    def build_commands(self, project: dict[str, Any], workspace_root: Path) -> tuple[Command, ...]: ...
    def test_command(self, project: dict[str, Any], node: dict[str, Any], *, scope: str | None=None, paths: tuple[str, ...]=()) -> Command: ...
    def lint_command(self, project: dict[str, Any], workspace_root: Path, targets: tuple[str, ...]) -> Command | None: ...
    def env_overrides(self, project: dict[str, Any], workspace_root: Path) -> dict[str, str]: ...
    def needs_target_env(self) -> bool: ...
    def prepare_workspace(self, project: dict[str, Any], workspace_root: Path) -> tuple[str, ...]: ...
    def environment_block(self, project: dict[str, Any], workspace_root: Path) -> str: ...
    def extract_test_functions(self, test_sources: dict[str, str]) -> tuple[list[str], list[str]]: ...
    def platform_lint(self, project: dict[str, Any], node: dict[str, Any], workspace_root: Path, *, platform: str='any') -> tuple[str, ...]: ...
    def remote_recipe(self, project: dict[str, Any], node: dict[str, Any], job_kind: str, *, platform: str='any') -> str: ...
    def remote_params(self, project: dict[str, Any], node: dict[str, Any], job_kind: str, *, targets: tuple[str, ...]=(), platform: str='any') -> dict[str, Any]: ...
    def parse_result(self, raw_output: str, exit_code: int, kind: str, *, timed_out: bool=False) -> ParseResult: ...
    def stub_failure_is_valid(self, result: ParseResult, *, integration: bool=False, expected_module: str | None=None) -> bool: ...

# nai/langs/registry.py
class UnknownLanguageError(LookupError):
    # Raised when a language has no registered adapter.
    ...

def register(adapter: LanguageAdapter) -> LanguageAdapter: ...
    # Register *adapter* under its ``id``.  Re-registering replaces it.

def unregister(language_id: str) -> None: ...
    # Remove *language_id* from the registry (plugins and tests).

def get(language_id: str | None) -> LanguageAdapter: ...
    # Return the adapter for *language_id* (defaults to Python).

def supported() -> list[str]: ...
    # Return the sorted ids of every registered adapter.

def is_registered(language_id: str | None) -> bool: ...
    # True when *language_id* names a registered adapter (no default fallback).

def all_adapters() -> dict[str, LanguageAdapter]: ...
    # Return a copy of the registry.

def language_id_for(project: dict[str, Any] | None) -> str | None: ...
    # The project's language id, or ``None`` when the owner left it undecided.

def language_for(project: dict[str, Any] | None) -> LanguageAdapter: ...
    # Return the adapter selected by ``project.settings.language``.

# re-exports: Any, LanguageAdapter

# nai/langs/support.py
@dataclass(frozen=True)
class SupportStatus:
    # Every criterion a language must satisfy to be usable.
    language: str
    adapter: bool
    knowledge: bool
    probe_defined: bool
    e2e_fixture: bool | None
    missing_knowledge: tuple[str, ...]
    @property
    def supported(self) -> bool: ...
        # Adapter, knowledge pack and probe -- the runtime criteria.
    @property
    def complete(self) -> bool: ...
        # Supported *and* not known to lack its CI e2e fixture.
    def to_dict(self) -> dict[str, object]: ...

def e2e_fixture_root() -> Path | None: ...
    # Directory holding per-language e2e fixtures, or ``None`` outside a checkout.

def fixture_path(language_id: str, *, root: Path | None=None) -> Path | None: ...

def support_status(language_id: str, *, fixture_root: Path | None=None) -> SupportStatus: ...
    # Compute the support status of *language_id*.

def supported_languages(*, fixture_root: Path | None=None) -> list[str]: ...
    # Sorted ids of every registered language that meets the runtime criteria.

def is_supported(language_id: str | None) -> bool: ...
    # True when *language_id* may be used for a project.

def require_supported(language_id: str | None) -> str: ...
    # Return the normalised id, or raise :class:`UnknownLanguageError`.

def unsupported_languages_in(text: str) -> list[str]: ...
    # Display names of languages mentioned in *text* that N-AI cannot build.

def supported_languages_block() -> str: ...
    # Prompt block listing the languages the pipeline may choose.

# re-exports: Path, dataclass, knowledge, registry
```

```nai-interface kind="python-api" target="nai/langs/base.py::Outcome,nai/langs/base.py::TestCase,nai/langs/base.py::ParseResult,nai/langs/base.py::StubFile,nai/langs/base.py::StubResult,nai/langs/base.py::Command,nai/langs/base.py::ToolCheck,nai/langs/selection.py,nai/langs/knowledge/__init__.py"
# nai/langs/base.py::Outcome
class Outcome(str, Enum):
    # Normalised result of a build/test command.
    ...

# nai/langs/base.py::TestCase
@dataclass(frozen=True)
class TestCase:
    # One test reported by a machine-readable result file.
    name: str
    outcome: str
    message: str

# nai/langs/base.py::ParseResult
@dataclass(frozen=True)
class ParseResult:
    # Normalised outcome plus the evidence the pipeline needs.
    outcome: Outcome
    exit_code: int
    tests: tuple[TestCase, ...]
    failure_messages: tuple[str, ...]
    raw_output: str
    marker_present: bool
    missing_module: str | None
    timed_out: bool

# nai/langs/base.py::StubFile
@dataclass(frozen=True)
class StubFile:
    rel_path: str
    content: str

# nai/langs/base.py::StubResult
@dataclass(frozen=True)
class StubResult:
    files: tuple[StubFile, ...]
    module_import: str
    package_name: str

# nai/langs/base.py::Command
@dataclass(frozen=True)
class Command:
    # An argv command.
    argv: tuple[str, ...]
    shell: bool
    network: bool

# nai/langs/base.py::ToolCheck
@dataclass(frozen=True)
class ToolCheck:
    # One toolchain binary an adapter needs, and how to ask for its version.
    name: str
    argv: tuple[str, ...]
    required: bool
    fallback: tuple[str, ...]

# nai/langs/selection.py
def language_of(obj: dict[str, Any] | None) -> str: ...
    # The normalised ``settings.language`` of *obj* ("" when unset).

def ancestor_chain(store: Any, node: dict[str, Any]) -> list[dict[str, Any]]: ...
    # *node* followed by its ancestors, nearest first (cycle-safe).

def application_of(store: Any, node: dict[str, Any]) -> dict[str, Any] | None: ...
    # The nearest ``application`` node for *node* (itself included), if any.

def language_id_for_node(project: dict[str, Any] | None, node: dict[str, Any] | None, store: Any | None=None) -> str | None: ...
    # Resolve the language id for *node*; ``None`` when nobody decided.

def adapter_for_node(project: dict[str, Any] | None, node: dict[str, Any] | None, store: Any | None=None) -> Any: ...
    # The adapter that builds *node*, raising when the language is undecided.

def application_settings(language_id: str, *, platform: str='any', package_name: str='') -> dict[str, Any]: ...
    # Normalised settings payload for an application node.

# re-exports: UNDECIDED

# nai/langs/knowledge/__init__.py
def knowledge_dir(language_id: str) -> Path: ...

def section_path(language_id: str, section: str) -> Path: ...

def has_pack(language_id: str) -> bool: ...
    # True when every section file exists and is non-empty.

def missing_sections(language_id: str) -> tuple[str, ...]: ...
    # Sections that are absent, empty or over the cap.

def load_section(language_id: str, section: str) -> str: ...
    # Return one section's text, or ``""`` when it is not shipped.

def sections_for_job(job_kind: str | None) -> tuple[str, ...]: ...
    # Pack sections to inject for *job_kind* (empty for unknown kinds).

def estimate_tokens(text: str) -> int: ...
    # The project-wide estimate: ``chars / 4`` rounded up.

def block(language_id: str, job_kind: str | None, *, sections: tuple[str, ...] | None=None) -> str: ...
    # Render the pack sections for *job_kind* as one prompt block.

# re-exports: Path
```

```nai-interface kind="python-api" target="nai/langs/probe.py,nai/langs/_common.py"
# nai/langs/probe.py
@dataclass(frozen=True)
class ToolStatus:
    # Probe result for one declared tool.
    name: str
    required: bool
    found: bool
    path: str
    version: str
    def to_dict(self) -> dict[str, object]: ...

@dataclass(frozen=True)
class ProbeResult:
    # Probe result for one language on one worker root.
    language: str
    root: str
    tools: tuple[ToolStatus, ...]
    @property
    def ok(self) -> bool: ...
        # True when every *required* tool is present.
    @property
    def missing(self) -> tuple[str, ...]: ...
        # Names of required tools that were not found.
    def to_dict(self) -> dict[str, object]: ...

def probe(language_id: str, *, root: str | Path | None=None, which: Callable[[str], str | None] | None=None, run: Callable[[list[str], Path], tuple[int, str]] | None=None) -> ProbeResult: ...
    # Probe *language_id*'s declared toolchain on *root* (default: this machine).

# re-exports: Callable, Path, ToolCheck, dataclass, registry

# nai/langs/_common.py
def pascal(value: str, *, fallback: str='Component') -> str: ...
    # ``"word-counter"`` -> ``"WordCounter"``; never empty, never leading digit.

def camel(value: str, *, fallback: str='component') -> str: ...
    # ``"word-counter"`` -> ``"wordCounter"``.

def snake(value: str, *, fallback: str='component') -> str: ...
    # ``"word-counter"`` -> ``"word_counter"``.

def kebab(value: str, *, fallback: str='component') -> str: ...
    # ``"WordCounter"`` -> ``"word-counter"``.

def components(project: dict[str, Any], contract: dict[str, Any] | None=None) -> list[dict[str, Any]]: ...
    # Components from the project's frozen map, else from the passed contract.

def component_entry(contract: dict[str, Any] | None, node: dict[str, Any]) -> dict[str, Any]: ...
    # The frozen contract entry for *node* (empty when absent).

def entities(contract: dict[str, Any] | None) -> list[dict[str, Any]]: ...

def parse_provide(provide: dict[str, Any]) -> tuple[str, list[tuple[str, str]], str]: ...
    # Return ``(name, [(param, type)], return_type)`` for one ``provides`` entry.

def structural_error(code: str, filename: str, *, preprocessor: bool=False, char_literals: bool=True) -> str | None: ...
    # Balance ``()``/``[]``/``{}`` while skipping comments and literals.

def integration_build_failure(output: str, module: str) -> bool: ...
    # True when a build failed *only* because ``module`` does not exist yet.
```
