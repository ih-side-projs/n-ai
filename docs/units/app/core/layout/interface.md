+++
format_version = 1
id = "nai.app.core.layout"
parent = "nai.app.core"
level = "component"
doc = "interface"
status = "unreviewed"
interface_source = "code"
hashes = { code = "sha256:4a16588247c50eceaba0e4eabc41dde36f3b999463908c01b531e9fdf36a7ff7", doc = "sha256:4da1048644001642a9db575bb772f2faf932783c6d63079d2e42ea1eefe54a74" }
+++

# Project layout, paths and manifest: interface

Exposes pure path builders (`project_root`, `node_dir`, `spec_path`, `src_dir`, `test_path`, Python layout
helpers, slug and relative-path safety), the output-root/marker/atomic-write guards in `paths`, and manifest
read/write/verify/hand-edit functions. It imports nothing else: paths flow in as relative strings and
validated `Path`s, and manifests flow back as dicts or `Mismatch` entries.

```nai-interface kind="python-api"
# nai/layout.py
def slugify(value: str) -> str: ...
    # Return a stable lowercase-hyphenated slug (total, never empty).

def unique_slug(base: str, existing: Iterable[str]) -> str: ...
    # Return ``base`` or ``base-2``, ``base-3`` ... not present in *existing*.

def project_root(output_root, project_slug: str): ...
    # Absolute project directory: ``<output_root>/<project-slug>``.

def node_path(slugs: Sequence[str]) -> str: ...
    # Join ancestor node slugs into a POSIX relative path (root = ``""``).

def node_dir(project_root, path: str=''): ...
    # Directory holding a node's specification; the root node uses the project root.

def spec_path(project_root, path: str=''): ...
    # ``SPEC.md`` for a node (root -> project root, child -> ``specs/<path>``).

def contract_path(project_root): ...
    # The frozen root interface contract.

def src_dir(project_root, path: str=''): ...
    # Source directory for a node (``src/`` for the root/flat layout).

def test_path(project_root, path: str='', filename: str | None=None): ...
    # Test directory or one test file for a node.

def manifest_path(project_root): ...
    # The project manifest (``.nai-manifest.json``).

def marker_path(project_root): ...
    # The project marker (``.nai-project``).

def relative_parts(value: str) -> tuple[str, ...]: ...
    # Split a relative POSIX/Windows path, rejecting absolute/traversal forms.

def is_safe_relative(value: str) -> bool: ...
    # True when *value* is a safe relative path (no absolute, ``..`` or NUL).

def safe_join(project_root, value: str): ...
    # Lexically join a safe relative path below *project_root*.

def relative_to_root(project_root, path): ...
    # Return *path* relative to *project_root* as POSIX text, or raise.

def module_slug(value: str) -> str: ...
    # A valid lowercase Python module/package identifier.

def project_package(project: dict) -> str: ...

def python_src_init_rel() -> str: ...

def python_package_init_rel(project: dict) -> str: ...

def python_source_rel(project: dict, node: dict) -> str: ...

def python_test_rel(node: dict) -> str: ...

def python_entities_rel(project: dict) -> str: ...

def python_source_path(project_root, project: dict, node: dict): ...

def python_test_path(project_root, node: dict): ...

def python_entities_path(project_root, project: dict): ...

# re-exports: Iterable, PurePosixPath, Sequence

# nai/paths.py
class LayoutError(ValueError):
    # Raised when a project/output path violates the layout policy.
    ...

def dangerous_root_reason(path: str | Path) -> str | None: ...
    # Return a human-readable reason when *path* is a forbidden root.

def validate_output_root(value: str | Path, *, create: bool=True) -> Path: ...
    # Expand, resolve and validate an output root (may be absolute).

def default_output_root(db_path: str | Path) -> Path: ...
    # Default output root next to (not inside) the ``.nai`` state directory.

def resolve_output_root(explicit: str | Path | None=None, *, settings: dict[str, Any] | None=None, env: Mapping[str, str] | None=None, db_path: str | Path | None=None) -> Path: ...
    # Resolve precedence: explicit > NAI_OUTPUT_ROOT > settings > default.

def read_marker(project_root: str | Path) -> dict[str, Any] | None: ...

def write_marker(project_root: str | Path, *, project_id: str, slug: str, name: str='') -> Path: ...

def prepare_project_dir(output_root: str | Path, slug: str, *, project_id: str, name: str='', allow_existing_marker: bool=True) -> Path: ...
    # Create (or reuse) ``<output_root>/<slug>`` and write its marker.

def resolve_within(project_root: str | Path, candidate: str | Path) -> Path: ...
    # Resolve *candidate* and require it to stay below *project_root*.

def resolve_relative(project_root: str | Path, relative: str) -> Path: ...
    # Resolve a relative-only path below the project root, following symlinks.

def write_atomic(path: str | Path, data: str | bytes, *, root: str | Path | None=None) -> Path: ...
    # Write *data* to *path* atomically (same-directory temp + replace).

# re-exports: Any, Mapping, Path, layout

# nai/manifest.py
@dataclass(frozen=True)
class Mismatch:
    relpath: str
    node_id: str | None
    stage: str | None
    expected: str | None
    actual: str | None
    reason: str

def sha256_bytes(data: bytes) -> str: ...

def sha256_text(text: str) -> str: ...

def sha256_file(path: str | Path) -> str | None: ...

def read(project_root: str | Path) -> dict[str, dict[str, Any]]: ...

def write(project_root: str | Path, files: dict[str, dict[str, Any]]) -> Path: ...
    # Atomically replace the manifest; entries are sorted for determinism.

def record(project_root: str | Path, relpath: str, *, node_id: str | None=None, stage: str | None=None, content: str | bytes | None=None) -> dict[str, Any]: ...
    # Record the current hash of *relpath* (or of *content* when supplied).

def remove(project_root: str | Path, relpath: str) -> None: ...

def verify(project_root: str | Path) -> list[Mismatch]: ...
    # Compare every manifest entry with the file currently on disk.

def force_accept(project_root: str | Path, relpath: str) -> dict[str, Any] | None: ...
    # Accept the current on-disk bytes for one entry (explicit force action).

def detect_hand_edits(store: Any, project: dict[str, Any], *, force: bool=False) -> list[Mismatch]: ...
    # Emit events and stale nodes for hand edits; optionally accept them.

def scan(project_root: str | Path, *, node_id: str | None=None, stage: str='imported') -> dict[str, dict[str, Any]]: ...
    # Build manifest entries for existing files (used by migration/relocation).

# re-exports: Any, Path, dataclass, layout, paths
```
