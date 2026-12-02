+++
format_version = 1
id = "nai.app.service"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.remote", "nai.app.sched"]
interface_source = "code"
hashes = { code = "sha256:f252d03160a005e02f41b8649e3ed12e7eec43ebb3177ba6646f85fcad15a7fd", doc = "sha256:595c3af8b2c45604d70f841a745e2c2036de1569dd87427c6f10a7b14a65b8cd" }
+++

# Service supervisor: interface

Exposes `ServiceConfig`, `ServiceDaemon` (lock, dispatch, status, restart, spawn job, shutdown,
`start_detached`, `wait_until_ready`), `ManagedProcess`, the control protocol (`request`, `read_request`,
`write_response`), `service_main` (`nai service ...`) and `daemon_main` (`python -m nai.service.daemon`).

Uses `nai.app.remote` for the worker API bind check and `nai.app.sched` to read `runner.json` health. Data
flows: the CLI or a detached process starts the supervisor; clients send JSON commands over
`service.sock`; children's stdout/stderr flow to log files; status flows back as one JSON response.

```nai-interface kind="python-api" target="nai/service/__init__.py,nai/service/cli.py::service_main,nai/service/config.py,nai/service/protocol.py::request,nai/service/daemon.py::ServiceDaemon,nai/service/daemon.py::daemon_main"
# nai/service/__init__.py
# re-exports: ServiceAlreadyRunning, ServiceConfig, ServiceDaemon, daemon_main, service_main

# nai/service/cli.py::service_main
def service_main(argv: list[str] | None=None) -> int: ...
    # Service main.

# nai/service/config.py
@dataclass
class ServiceConfig:
    # Settings for the supervisor. Defaults keep everything inside .nai/.
    state_dir: Path
    start_web: bool
    start_runner: bool
    web_host: str
    web_port: int
    start_remote: bool
    remote_host: str
    remote_port: int
    remote_insecure_lan: bool
    db_path: Path | None
    runner_args: list[str]
    python: str | None
    auto_restart: bool
    restart_limit: int
    restart_backoff: float
    stop_timeout: float
    poll_interval: float
    stable_seconds: float
    job_history: int
    log_max_bytes: int
    log_backups: int
    socket_name: str
    pid_name: str
    lock_name: str
    children_name: str
    log_dir_name: str
    @property
    def socket_path(self) -> Path: ...
        # Socket path.
    @property
    def pid_path(self) -> Path: ...
        # Pid path.
    @property
    def lock_path(self) -> Path: ...
        # Single-instance flock file.
    @property
    def children_path(self) -> Path: ...
        # Record of live child pids, used to reap orphans after a supervisor crash.
    @property
    def log_dir(self) -> Path: ...
        # Log dir.
    @property
    def effective_db_path(self) -> Path: ...
        # Effective db path.
    @classmethod
    def from_env(cls, state_dir: str | Path | None=None, **overrides) -> ServiceConfig: ...
        # Build an instance from environment variables.
    def check_remote_bind(self) -> None: ...
        # Refuse a non-loopback worker API bind unless insecure LAN mode was explicitly requested.
    def child_env(self) -> dict[str, str]: ...
        # Build the environment for a child process.

# re-exports: Path, dataclass, field

# nai/service/protocol.py::request
def request(path: Path, command: str, **args: Any) -> dict[str, Any]: ...
    # Send one request and return the parsed response.

# nai/service/daemon.py::ServiceDaemon
class ServiceDaemon:
    # Supervises child processes and answers control requests on a Unix socket.
    def __init__(self, config: ServiceConfig): ...
        # Initialize the object.
    def acquire_lock(self) -> None: ...
        # Take the state directory's flock; the OS releases it if this process dies.
    def release_lock(self) -> None: ...
        # Release lock.
    def reap_orphans(self) -> list[int]: ...
        # Stop children recorded by a previous supervisor that died without stopping them.
    def dispatch(self, cmd: str, args: dict[str, Any]) -> Any: ...
        # Handle a control command. Also usable directly in tests.
    def status(self) -> dict[str, Any]: ...
        # Status.
    def tail_log(self, name: str, lines: int=100) -> str: ...
        # Tail log.
    def restart_component(self, name: str) -> dict[str, Any]: ...
        # Restart one child or job; an empty name (or 'all') restarts every child in place.
    def spawn_job(self, argv: list[str], name: str | None=None) -> dict[str, Any]: ...
        # Spawn a new `nai ...` instance as a supervised job.
    def shutdown_children(self) -> None: ...
        # Stop every child and running job in parallel: SIGTERM all, then wait against one deadline.
    def run_forever(self) -> int: ...
        # Supervisor main loop (blocking).
    def start_detached(self) -> int: ...
        # Spawn a detached supervisor process and return its PID.
    def wait_until_ready(self, timeout: float=10.0) -> str | None: ...
        # After start_detached(): wait for the control socket. Returns None when ready, else an error message.

# nai/service/daemon.py::daemon_main
def daemon_main(argv: list[str] | None=None) -> int: ...
    # Entry point for `python -m nai.service.daemon`.
```

```nai-interface kind="cli" target="nai.service.cli:service_main"
nai service
  --state-dir STATE_DIR
  --host HOST
  --port PORT
  nai service cancel
    id
  nai service exec
    --name NAME
    argv  [nargs=...]
  nai service jobs
  nai service logs
    name  [nargs=?]
    --lines/-n LINES
  nai service restart
    name  [nargs=?]
  nai service shell
  nai service start
    --foreground
    --no-web
    --no-runner
    --remote
    --remote-insecure
  nai service status
    --json
  nai service stop
```
