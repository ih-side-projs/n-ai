+++
format_version = 1
id = "nai.app.langs"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
interface_source = "code"
hashes = { code = "sha256:fecd1b903b8c5b81c615688c2d0533e6f1362eb428c0d3af3e9b0903117f0b76", doc = "sha256:a56eb3adc429e1b394da061e65f38d4b628aca441da5eba6468cdd2753352637" }
+++

# Language adapters: interface

The package exposes the adapter protocol and result types, plus the `registry`, `selection`, `support`, `probe` and `knowledge` modules. Callers resolve an adapter from project/node records through `registry` or `selection`; they never hold a language list. Data flows in from project settings and frozen contracts and out as paths, commands and `ParseResult` values; only `prepare_workspace` writes, and only the build files an adapter owns.

```nai-interface kind="python-api" target="nai/langs/registry.py,nai/langs/selection.py,nai/langs/support.py"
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

