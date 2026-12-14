+++
format_version = 1
id = "nai.app.exec"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
interface_source = "code"
hashes = { code = "sha256:cd29a8c8434d5432a56df6699f038dce3248166c108d2e8ecccf4290caf0c90e", doc = "sha256:333687b7a67a78cd5aca73be7bd4a04a8185b342bc6df530bb372b3bdd439f0a" }
+++

# Command execution: interface

Exposes `make_target`, `LocalTarget`, `DockerTarget`, the `ExecutionTarget` protocol, `RunResult`,
`Capabilities`, `OutputCapture`, the phase/exit-code constants, and the env/argv helpers (`scrub_env`,
`is_secret`, `as_argv`, `needs_shell`, `shell_argv`, `require_docker`). It uses only the standard library.

Callers (the runner, build/verify/integrate steps, the model-facing `run_command` tool and toolchain
probes) pass an argv and options; the target returns a `RunResult` and reports its enforced capabilities.
No language logic lives here.

```nai-interface kind="python-api"
# nai/exec/__init__.py
def make_target(root: str | Path, *, docker_image: str | None=None, default_timeout: float=600.0, output_cap: int | None=None, on_note=None, sink=None, **options: object) -> ExecutionTarget: ...
    # Build the execution target for *root*.

def capabilities_for(target: ExecutionTarget) -> Mapping[str, object]: ...
    # Convenience: ``target.capabilities().to_dict()``.

# re-exports: BaseTarget, CANCEL_EXIT, Capabilities, DEFAULT_ENV, DockerTarget, ENV_ALLOWLIST, ExecError, ExecutionTarget, LocalTarget, OutputCapture, PHASE_RUN, PHASE_SETUP, RunResult, SECRET_PREFIXES, TIMEOUT_EXIT, as_argv, is_secret, needs_shell, require_docker, scrub_env, shell_argv

# nai/exec/docker.py
class DockerTarget(BaseTarget):
    # Run commands in a named container with no network and hard limits.
    def __init__(self, root: str | Path, image: str, *, default_timeout: float=600.0, default_cap: int=1 << 20, memory: str='2g', cpus: str='2', pids_limit: int=512, user: str | None=None, on_note=None, sink=None): ...
    def capabilities(self) -> Capabilities: ...
    def describe(self) -> str: ...
    def close(self) -> None: ...
        # Remove the run and setup containers (idempotent).
    def cancel(self) -> bool: ...
        # Kill the container running the command (named container, ``docker kill``).
    def run(self, argv: Iterable[str], cwd: str | None=None, env_overrides: Mapping[str, object] | None=None, timeout: float | None=None, cancel_event: object | None=None, output_cap: int | None=None, *, phase: str=PHASE_RUN, network: bool | None=None) -> RunResult: ...

def require_docker() -> str: ...
    # Return the ``docker`` path or raise :class:`ExecError`.

# re-exports: BaseTarget, CANCEL_EXIT, Capabilities, ExecError, Iterable, Mapping, OutputCapture, PHASE_RUN, Path, RunResult, TIMEOUT_EXIT

# nai/exec/local.py
class LocalTarget(BaseTarget):
    # Run commands as a process group on the host.
    def __init__(self, root: str | Path, *, default_timeout: float=600.0, default_cap: int=1 << 20, memory_bytes: int=DEFAULT_MEMORY_BYTES, pids_limit: int=DEFAULT_PIDS_LIMIT, isolate_network: bool=True, on_note=None, sink=None): ...
    def capabilities(self) -> Capabilities: ...
    def describe(self) -> str: ...
    def cancel(self) -> bool: ...
        # Kill the running process group.  Returns True when something ran.
    def close(self) -> None: ...
        # Idempotent: nothing to release for local runs.
    def run(self, argv: Iterable[str], cwd: str | None=None, env_overrides: Mapping[str, object] | None=None, timeout: float | None=None, cancel_event: object | None=None, output_cap: int | None=None, *, phase: str=PHASE_RUN, network: bool | None=None) -> RunResult: ...

# re-exports: BaseTarget, CANCEL_EXIT, Capabilities, Iterable, Mapping, OutputCapture, PHASE_RUN, Path, RunResult, TIMEOUT_EXIT

# nai/exec/target.py
class ExecError(RuntimeError):
    # A target could not be prepared or driven (missing docker, bad limits).
    ...

def is_secret(name: str) -> bool: ...
    # True when *name* looks like a credential and must never be forwarded.

def scrub_env(env_overrides: Mapping[str, object] | None=None, *, allowlist: Iterable[str]=ENV_ALLOWLIST, extra: Mapping[str, object] | None=None) -> dict[str, str]: ...
    # Return the environment a child is allowed to see.

@dataclass(frozen=True)
class Capabilities:
    # What a target can actually enforce; ``describe()`` renders it.
    mode: str
    network_off: bool
    filesystem_isolated: bool
    memory_limit: bool
    cpu_limit: bool
    pids_limit: bool
    capability_drop: bool
    no_new_privileges: bool
    user_namespace: bool
    real_cancel: bool
    streaming: bool
    def to_dict(self) -> dict[str, object]: ...

@dataclass(frozen=True)
class RunResult:
    # The outcome of one command.
    argv: tuple[str, ...]
    exit_code: int
    output: str
    duration: float
    timed_out: bool
    cancelled: bool
    truncated: bool
    mode: str
    network: str
    weaker_isolation: bool
    error: str
    notes: tuple[str, ...]
    @property
    def ok(self) -> bool: ...
    def to_dict(self) -> dict[str, object]: ...

class OutputCapture:
    # Streams a child's output while retaining only a head+tail window.
    def __init__(self, cap: int=1 << 20, sink: Callable[[str], None] | None=None): ...
    def feed(self, chunk: str) -> None: ...
    @property
    def truncated(self) -> bool: ...
    def text(self) -> str: ...

@runtime_checkable
class ExecutionTarget(Protocol):
    # The only way N-AI runs a command.
    def run(self, argv: Iterable[str], cwd: str | None=None, env_overrides: Mapping[str, object] | None=None, timeout: float | None=None, cancel_event: object | None=None, output_cap: int | None=None, *, phase: str=PHASE_RUN, network: bool | None=None) -> RunResult: ...
        # Run *argv* and return its result.  Never raises for a failing command.
    def capabilities(self) -> Capabilities: ...
        # What this target can enforce.
    def describe(self) -> str: ...
        # One line for logs and ``nai doctor``.
    def close(self) -> None: ...
        # Release containers or other resources (idempotent).

def shell_argv(command: str) -> list[str]: ...
    # argv for a step an adapter explicitly marks as a shell step.

def as_argv(command: str | Iterable[str]) -> list[str]: ...
    # Normalise a command to argv without ever invoking a shell.

def needs_shell(command: str) -> bool: ...
    # True when a string command uses unquoted shell syntax.

@dataclass
class BaseTarget:
    # Shared plumbing: env scrubbing, phase/network resolution, notes.
    root: object
    default_timeout: float
    default_cap: int
    notes: list[str]

# re-exports: Callable, Iterable, Mapping, Protocol, dataclass, deque, field, runtime_checkable
```

