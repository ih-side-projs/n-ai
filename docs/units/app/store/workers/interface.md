+++
format_version = 1
id = "nai.app.store.workers"
parent = "nai.app.store"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.store.base"]
interface_source = "code"
hashes = { code = "sha256:1232f14ccf37396ae06c8b8fbb4637e67f4298ab6e0871f63b46db21d9886b94", doc = "sha256:1e39ae26c46aabac545d5c355ec153a5d097cd0000a42a7e7d79bafab3faf1d1" }
+++

# Workers and remote tasks: interface

Exposes the registry (`add_worker`, `list_workers`, `get_worker`, `revoke_worker`, `touch_worker`,
`worker_for_token`, `online_workers`, `workers_with_caps`) and the task queue (`create_remote_task`,
`get_remote_task`, `list_remote_tasks`, `cancel_remote_task`, `claim_remote_task`,
`heartbeat_remote_task`, `finish_remote_task`, `fail_remote_task`, `expire_remote_tasks`). Uses
`nai.app.store.base`.

`nai remote serve` authenticates requests with `worker_for_token`, claims and completes tasks, and writes
`workers`/`remote_tasks`; the runner enqueues, cancels and expires them. Rows flow out as decoded dicts.

```nai-interface kind="python-api"
# nai/store/workers.py
class WorkersMixin(StoreBase):
    # Remote workers, bearer tokens and the remote-task queue.
    @staticmethod
    def hash_worker_token(token: str) -> str: ...
        # Return the stored form of a worker bearer token.
    def add_worker(self, name: str, token_hash: str, *, capabilities: Sequence[str]=(), toolchains: dict[str, Any] | None=None) -> dict[str, Any]: ...
        # Register a worker; the caller keeps the plaintext token.
    def list_workers(self) -> list[dict[str, Any]]: ...
        # Every registered worker, revoked ones included.
    def get_worker(self, identifier: str) -> dict[str, Any] | None: ...
        # Look a worker up by id or name.
    def revoke_worker(self, identifier: str) -> bool: ...
        # Mark a worker revoked so its token stops authenticating.
    def touch_worker(self, worker_id: str, *, capabilities: Sequence[str] | None=None, toolchains: dict[str, Any] | None=None, now: str | None=None) -> None: ...
        # Record a heartbeat: ``last_seen`` plus any capability refresh.
    def worker_for_token(self, token: str) -> dict[str, Any] | None: ...
        # Resolve a bearer token in constant time; revoked workers never match.
    def online_workers(self, *, lease_seconds: float=60, now: str | None=None) -> list[dict[str, Any]]: ...
        # Workers whose last heartbeat is inside the lease window.
    def workers_with_caps(self, required_caps: Sequence[str], *, lease_seconds: float=60, now: str | None=None) -> list[dict[str, Any]]: ...
        # Online workers that declare every required capability.
    def create_remote_task(self, project_id: str, recipe: str, snapshot_sha: str, *, job_id: str | None=None, params: dict[str, Any] | None=None, required_caps: Sequence[str]=(), now: str | None=None) -> dict[str, Any]: ...
        # Queue one named recipe for a worker with the required capabilities.
    def get_remote_task(self, task_id: str) -> dict[str, Any] | None: ...
        # Fetch one task by id.
    def list_remote_tasks(self, *, project_id: str | None=None, worker_id: str | None=None, status: str | None=None, limit: int=50) -> list[dict[str, Any]]: ...
        # Most recent tasks first, optionally filtered.
    def cancel_remote_task(self, task_id: str, *, reason: str='', now: str | None=None) -> bool: ...
        # Ask a worker to stop; the heartbeat response carries the cancel flag.
    def claim_remote_task(self, worker_id: str, capabilities: Sequence[str], *, lease_seconds: float=60, max_redeliveries: int=3, now: str | None=None) -> dict[str, Any] | None: ...
        # Atomically lease the oldest queued task this worker can run.
    def heartbeat_remote_task(self, task_id: str, worker_id: str, *, lease_seconds: float=60, max_redeliveries: int=3, now: str | None=None) -> dict[str, Any] | None: ...
        # Extend a lease and tell the worker whether to stop.
    def finish_remote_task(self, task_id: str, worker_id: str, result: dict[str, Any], *, now: str | None=None) -> bool: ...
        # Record a worker's result. A cancelled task ignores late results.
    def fail_remote_task(self, task_id: str, worker_id: str, error: str, *, now: str | None=None) -> bool: ...
        # Mark a claimed task failed (the worker could not even run it).
    def expire_remote_tasks(self, *, max_redeliveries: int=3, now: str | None=None) -> list[str]: ...
        # Requeue expired leases; the third expiry fails the task as infrastructure.

# re-exports: Any, Sequence, StoreBase, StoreError, canonical_json, new_id, utc_now
```

Tables owned (schema after all migrations):

```nai-interface kind="sql-schema" target="nai.store:Store#workers,remote_tasks"
CREATE TABLE remote_tasks ( id TEXT PRIMARY KEY, project_id TEXT NOT NULL, job_id TEXT, recipe TEXT NOT NULL, params_json TEXT NOT NULL DEFAULT '{}', snapshot_sha TEXT NOT NULL, required_caps TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'claimed', 'done', 'failed', 'cancelled')), lease_expires_at TEXT, worker_id TEXT, redeliveries INTEGER NOT NULL DEFAULT 0 CHECK (redeliveries >= 0), result_json TEXT NOT NULL DEFAULT '{}', error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE, FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE SET NULL, FOREIGN KEY (worker_id) REFERENCES workers(id) ON DELETE SET NULL );
CREATE TABLE workers ( id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, token_hash TEXT NOT NULL, capabilities_json TEXT NOT NULL DEFAULT '[]', toolchains_json TEXT NOT NULL DEFAULT '{}', last_seen TEXT, revoked INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0, 1)), created_at TEXT NOT NULL );
CREATE INDEX idx_remote_tasks_project ON remote_tasks(project_id);
CREATE INDEX idx_remote_tasks_status ON remote_tasks(status, created_at);
CREATE INDEX idx_remote_tasks_worker ON remote_tasks(worker_id);
CREATE INDEX idx_workers_last_seen ON workers(last_seen);
```
