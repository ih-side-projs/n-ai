+++
format_version = 1
id = "nai.app.sched"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.cli", "nai.app.core.llm", "nai.app.core.text", "nai.app.core.workspace", "nai.app.docs", "nai.app.langs.base", "nai.app.spec", "nai.app.store"]
interface_source = "code"
hashes = { code = "sha256:01cc6c068c53e3dc6a63b8a1dcd48afff242cf0fc95afb3cc2c3416041ce04fb", doc = "sha256:0e5efbc66be7350c31468448e9719f0595f449077fedf7a77b0f03db82925549" }
+++

# Scheduler and runner: interface

Exposes `Runner`, the `HandlerRegistry`/`JobResult` types, `SchedConfig`, the budget helpers (`Budget`,
`Usage`, `budget_for`), `read_health`, and the `nai run` CLI. Uses the store for all persistence, spec
planners/handlers for job kinds, the LLM and config modules for model access, the workspace for project
roots, and the terminal for logs.

Data flows: the store's queued jobs and commands enter the runner; planners add jobs back to the store;
handlers receive a `RunContext` that wraps the store, workspace and model client; health leaves through
`runner.json`.

```nai-interface kind="python-api" target="nai/sched/__init__.py,nai/sched/runner.py::Runner,nai/sched/config.py,nai/sched/registry.py::JobResult,nai/sched/registry.py::HandlerRegistry,nai/sched/budget.py::Budget,nai/sched/budget.py::Usage,nai/sched/budget.py::budget_for,nai/sched/readiness.py::walk_nodes,nai/sched/health.py::read_health"
# nai/sched/__init__.py
# re-exports: BudgetExceeded, HandlerRegistry, JobCancelled, JobResult, PlanContext, Runner, RunnerAlreadyRunning, SchedConfig, SchedError, read_health

# nai/sched/runner.py::Runner
class Runner:
    def __init__(self, store, llm=None, *, app_config: Config | None=None, sched: SchedConfig | None=None, state_dir: str | Path='.nai', clock=None, workspace_factory=None, registry: HandlerRegistry | None=None): ...
    def register_planner(self, fn) -> None: ...
        # fn(PlanContext) is called for every active, unpaused project about every plan_interval_seconds (and right
    def mark_dirty(self) -> None: ...
    def stop(self, graceful: bool=True) -> None: ...
        # Graceful: start no new jobs, let running ones finish, then run() returns. Hard: also cancel running jobs and put
    def cancel_job(self, job_id: str, reason: str='cancel') -> bool: ...
    def set_runner_paused(self, flag: bool, project_id: str | None) -> None: ...
    def set_project_paused(self, project_id: str, flag: bool) -> None: ...
    def model_client(self, profile: ModelProfile) -> ModelClient: ...
    def profile_for(self, project: dict) -> ModelProfile: ...
        # Store profile by the project's settings["model_profile"], else the TOML profile, else the built-in default.
    def workspace_for(self, project: dict): ...
    def node_usage(self, node: dict | None, extra_tokens: int=0, extra_seconds: float=0.0) -> Usage: ...
    def budget_problem(self, ctx: RunContext) -> str | None: ...
        # Mid-job budget check (called from the worker thread): tokens and wall-clock only; attempts are counted at start.
    def run(self, *, drain: bool=False, max_steps: int | None=None) -> dict: ...
        # Run until stopped. drain=True also returns when nothing is queued or running. Returns the stats dict.
    def start(self) -> None: ...
        # Hook up recording, restore pause state and recover from a crash. Called by run(), and by step() if needed.
    def close(self) -> None: ...
    def step(self, wait: float=0.0) -> bool: ...
        # One loop iteration. Returns True if anything happened. Never lets one bad pass kill the runner.
    def recover(self) -> dict: ...
        # SCH-7 / X4: jobs left `running` by a crash go back to `queued`; the report goes to events.

# nai/sched/config.py
@dataclass
class SchedConfig:
    poll_seconds: float
    plan_interval_seconds: float
    heartbeat_seconds: float
    concurrency: int
    max_consecutive_jobs: int
    max_batch_seconds: float
    windows: list[str]
    until: datetime | None
    budgets: dict
    attempt_job_kinds: list[str]
    transient_retries: int
    remote_infra_retries: int
    backoff_start_seconds: float
    backoff_max_seconds: float
    require_parent_contract_approval: bool
    record_call_artifacts: bool
    record_log_events: bool
    max_log_events_per_job: int
    plugins: list[str]
    threaded: bool
    @classmethod
    def from_table(cls, table: dict | None) -> SchedConfig: ...
    @classmethod
    def from_toml(cls, path: str | Path | None) -> SchedConfig: ...

# re-exports: Path, dataclass, datetime, field, fields

# nai/sched/registry.py::JobResult
@dataclass
class JobResult:
    ok: bool
    result: dict
    error: str | None
    requeue: bool
    @classmethod
    def success(cls, **result) -> JobResult: ...
    @classmethod
    def failure(cls, error: str, **result) -> JobResult: ...
    def get(self, key: str, default: Any=None) -> Any: ...

# nai/sched/registry.py::HandlerRegistry
class HandlerRegistry:
    def __init__(self): ...
    def register(self, kind: str, handler: Callable, *, uses_model: bool=True) -> None: ...
        # `uses_model=False` for jobs that never call a model (verify, integrate): they run in any batch, cause no swap.
    def job_handler(self, kind: str, *, uses_model: bool=True): ...
    def get(self, kind: str) -> Entry | None: ...
    def kinds(self) -> list[str]: ...

# nai/sched/budget.py::Budget
@dataclass(frozen=True)
class Budget:
    max_attempts: int
    max_wall_seconds: float
    max_tokens: int
    def scaled(self, factor: float) -> Budget: ...
        # e.g. the escalation pass of BLD-9 gets a larger token and time budget (job input_ref budget_multiplier).

# nai/sched/budget.py::Usage
@dataclass
class Usage:
    attempts: int
    tokens: int
    seconds: float

# nai/sched/budget.py::budget_for
def budget_for(defaults: dict, project_settings: dict | None, multiplier: float=1.0) -> Budget: ...
    # Built-in < runner defaults < project settings["budgets"]. Keys: max_attempts, max_wall_seconds, max_tokens.

# nai/sched/readiness.py::walk_nodes
def walk_nodes(store, project_id: str) -> list[dict]: ...
    # All nodes of a project, parents before children (list_nodes only returns one level at a time).

# nai/sched/health.py::read_health
def read_health(state_dir: Path, stale_after: float=15.0) -> dict | None: ...
    # The last health snapshot plus `alive` (heartbeat newer than stale_after seconds and state not stopped).
```

```nai-interface kind="cli" target="nai.sched.cli:build_parser"
nai run
  --db DB
  --state-dir STATE_DIR
  --config FILE
  --base-url BASE_URL
  --api-key API_KEY
  --drain
  --until WHEN
  --window HH:MM-HH:MM
  --concurrency CONCURRENCY
  --max-consecutive MAX_CONSECUTIVE
  --max-batch-seconds MAX_BATCH_SECONDS
  --poll POLL
  --plugin MODULE
  --no-call-artifacts
  --backup-dir BACKUP_DIR
  --backup-keep BACKUP_KEEP
```
