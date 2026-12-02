+++
format_version = 1
id = "nai.app.remote"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.exec", "nai.app.spec", "nai.app.store", "nai.app.store.base"]
interface_source = "code"
hashes = { code = "sha256:6be0e44036357b2aaf05f0b72f9eebb6dc567da8f22bce2cf3ad21643937bb0d", doc = "sha256:60ddfad0055fbeb604a2ded62982ac09f8a9cff6203b7e4c611257e624f0210b" }
+++

# Remote workers: interface

Exposes the recipe registry (`RECIPES`, `spec_for`, `validate_params`, `render_argv`), snapshots
(`snapshot_tree`, `prune_snapshots`, `extract_snapshot`, `default_snapshot_dir`), routing (`route_for`,
`target_for`, `node_platform`), `RemoteTarget`, the FastAPI worker app (`create_worker_app`,
`serve_worker_api`, `check_bind`), the worker agent (`WorkerConfig`, `WorkerAgent`, `worker_main`) and the
`nai worker` / `nai remote` CLIs.

Uses `nai.app.exec` for its base target and env/limits, `nai.app.spec` for platform resolution,
`nai.app.store` for the task queue and `nai.app.store.base` for store errors. Data flows: the runner
snapshots and queues a task; the task and snapshot address flow to the worker API; the worker returns an
exit code and output; routing picks remote or local before any command starts.

```nai-interface kind="python-api" target="nai/remote/__init__.py,nai/remote/target.py::RemoteTarget,nai/remote/routing.py,nai/remote/recipes.py::RecipeSpec,nai/remote/recipes.py::spec_for,nai/remote/recipes.py::validate_params,nai/remote/recipes.py::render_argv,nai/remote/snapshots.py::Snapshot,nai/remote/snapshots.py::snapshot_tree,nai/remote/snapshots.py::prune_snapshots,nai/remote/snapshots.py::extract_snapshot,nai/remote/snapshots.py::default_snapshot_dir,nai/remote/server.py::create_worker_app,nai/remote/server.py::serve_worker_api,nai/remote/server.py::check_bind"
# nai/remote/__init__.py
# re-exports: InfrastructureError, ParamSpec, RECIPES, RecipeError, RecipeSpec, RemoteError, RemoteTarget, SnapshotError, WorkerUnavailable, extract_snapshot, node_platform, prune_snapshots, render_argv, route_for, snapshot_tree, spec_for, subtree_has_platform, target_for, validate_params

# nai/remote/target.py::RemoteTarget
class RemoteTarget(BaseTarget):
    # Queue one recipe and wait for a worker to finish it.
    def __init__(self, root: str | Path, store: Any, *, project_id: str, recipe: str, params: Mapping[str, Any] | None=None, required_caps: Iterable[str]=(), job_id: str | None=None, snapshot_ignore: Iterable[str]=(), snapshot_dir: str | Path | None=None, cache_dirs: Iterable[str]=(), worker_wait_seconds: float=60.0, poll_seconds: float=0.25, expire_seconds: float=15.0, keep_snapshots: int=5, default_timeout: float=600.0, default_cap: int=2 * 1024 * 1024, on_note: Any=None): ...
    def capabilities(self) -> Capabilities: ...
    def describe(self) -> str: ...
    def cancel(self) -> bool: ...
        # Ask the task to stop; the worker's next heartbeat carries the flag.
    def close(self) -> None: ...
        # Nothing to release: tasks and snapshots outlive one target.
    def run(self, argv: Iterable[str], cwd: str | None=None, env_overrides: Mapping[str, object] | None=None, timeout: float | None=None, cancel_event: object | None=None, output_cap: int | None=None, *, phase: str=PHASE_RUN, network: bool | None=None) -> RunResult: ...
        # Snapshot, enqueue and wait.  *argv* is recorded but not sent.

# nai/remote/routing.py
def node_platform(store: Any, node: dict[str, Any] | None) -> str: ...
    # Return the platform a node builds for (``any`` when unknown).

def subtree_has_platform(store: Any, project_id: str, node_id: str, platform: str=MACOS) -> bool: ...
    # True when *node_id* or any descendant builds for *platform*.

def remote_enabled(project: dict[str, Any]) -> bool: ...
    # ``settings.remote.enabled`` turns remote routing on (default off).

def integration_scope(store: Any, node: dict[str, Any] | None) -> str | None: ...
    # The node whose subtree an integration job verifies.

def resolved_platform(store: Any, project: dict[str, Any], node: dict[str, Any] | None) -> str: ...
    # The platform a node's commands must run on.

def route_for(project: dict[str, Any], node: dict[str, Any] | None, job_kind: str, *, store: Any=None) -> tuple[bool, str]: ...
    # Return ``(remote?, reason)`` for one job's commands.

def target_for(project: dict[str, Any], node: dict[str, Any] | None, job_kind: str, recipe: str, *, store: Any=None, local_target: Any=None, make_remote: Callable[[str], Any] | None=None) -> Any: ...
    # Pick the execution target for one command.

# re-exports: Any, Callable, PLATFORMS, RemoteError

# nai/remote/recipes.py::RecipeSpec
@dataclass(frozen=True)
class RecipeSpec:
    # A recipe the orchestrator may ask a worker to run.
    id: str
    params: Mapping[str, ParamSpec]
    capabilities: tuple[str, ...]
    timeout: float
    description: str

# nai/remote/recipes.py::spec_for
def spec_for(recipe: str) -> RecipeSpec: ...
    # Look up a recipe, rejecting unknown ids.

# nai/remote/recipes.py::validate_params
def validate_params(spec: RecipeSpec, params: Mapping[str, Any] | None) -> dict[str, Any]: ...
    # Return the normalised parameters or raise :class:`RecipeError`.

# nai/remote/recipes.py::render_argv
def render_argv(spec: RecipeSpec, template: Sequence[str], params: Mapping[str, Any] | None, variables: Mapping[str, Any] | None=None) -> list[str]: ...
    # Render a validated argv template into concrete arguments.

# nai/remote/snapshots.py::Snapshot
@dataclass(frozen=True)
class Snapshot:
    # A content-addressed project archive.
    sha: str
    path: Path
    files: int
    def to_dict(self) -> dict[str, object]: ...

# nai/remote/snapshots.py::snapshot_tree
def snapshot_tree(root: str | Path, ignore: Iterable[str]=(), *, dest_dir: str | Path | None=None, keep: int=5, protect: Iterable[str]=()) -> Snapshot: ...
    # Archive *root* deterministically and return its content address.

# nai/remote/snapshots.py::prune_snapshots
def prune_snapshots(dest_dir: str | Path, *, keep: int=5, protect: str | Iterable[str] | None=None) -> list[Path]: ...
    # Keep the newest *keep* archives; never remove a protected sha (the one just written, or one

# nai/remote/snapshots.py::extract_snapshot
def extract_snapshot(archive: str | Path, dest: str | Path, *, max_members: int=MAX_MEMBERS, max_total_bytes: int=MAX_TOTAL_BYTES) -> list[str]: ...
    # Extract *archive* into *dest*, rejecting anything that could escape it.

# nai/remote/snapshots.py::default_snapshot_dir
def default_snapshot_dir(db_path: str | Path) -> Path: ...
    # Where the orchestrator writes snapshots and the worker API serves them: ``<db dir>/snapshots``.

# nai/remote/server.py::create_worker_app
def create_worker_app(store: Any, *, snapshot_dir: str | Path, lease_seconds: float=60.0, max_redeliveries: int=3, poll_seconds: float=0.2, max_wait: float=30.0, on_note: Callable[[str, str], None] | None=None) -> FastAPI: ...
    # Build the worker-facing app around a writable :class:`nai.store.Store`.

# nai/remote/server.py::serve_worker_api
def serve_worker_api(store: Any, *, host: str='127.0.0.1', port: int=8765, snapshot_dir: str | Path, lease_seconds: float=60.0, certfile: str | None=None, keyfile: str | None=None, insecure_lan: bool=False) -> None: ...
    # Run the worker API with uvicorn on its own listener.

# nai/remote/server.py::check_bind
def check_bind(host: str, *, certfile: str | None=None, keyfile: str | None=None, insecure_lan: bool=False) -> None: ...
    # Refuse a non-loopback bind without TLS or an explicit opt-in.
```

```nai-interface kind="cli" target="nai.remote.cli:worker_cli"
nai worker
  nai worker add
    name
    --capability CAP
    --capabilities CAPABILITIES
    --toolchain NAME=VERSION
    --db DB
  nai worker list
    --json
    --db DB
  nai worker revoke
    worker
    --db DB
```

```nai-interface kind="cli" target="nai.remote.cli:remote_cli"
nai remote
  nai remote serve
    --db DB
    --host HOST
    --port PORT
    --snapshots SNAPSHOTS
    --lease LEASE
    --certfile CERTFILE
    --keyfile KEYFILE
    --insecure-lan
  nai remote status
    --db DB
    --json
    --limit LIMIT
```
