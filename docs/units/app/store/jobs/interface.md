+++
format_version = 1
id = "nai.app.store.jobs"
parent = "nai.app.store"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.store.base"]
interface_source = "code"
hashes = { code = "sha256:f48dcb821ec9fdfb9910cdabc2ec09ebe9cc5bb718ae750d1ec8b6a7416d4fd3", doc = "sha256:a0c0612fd88801863b3c2648f833ad9e67ec1f5e9a8f34bc76add29166783efc" }
+++

# Jobs, commands and events: interface

Exposes event and job queries (`list_events`, `list_jobs`), job lifecycle (`create_job`, `update_job`,
`get_job`) and the command inbox (`enqueue_command`, `claim_commands`, `complete_command`,
`list_commands`). Uses `nai.app.store.base` for the transaction, events and constants.

The web process appends commands in (through `enqueue_command`) and the runner claims them; job rows are
written by the runner and read by planners, the web and tests. Listings flow outward as decoded dicts.

```nai-interface kind="python-api"
# nai/store/jobs.py
class JobsMixin(StoreBase):
    # Jobs, append-only event listing and the control-command inbox.
    def list_events(self, project_id: str, *, node_id: str | None=None, limit: int=500) -> list[dict[str, Any]]: ...
        # Return the most recent `limit` events, in chronological order.
    def create_job(self, project_id: str, kind: str, model_role: str, *, node_id: str | None=None, attempt: int=1, input_ref: dict[str, Any] | None=None, job_id: str | None=None) -> str: ...
    def update_job(self, job_id: str, **changes: Any) -> None: ...
    def get_job(self, job_id: str) -> dict[str, Any] | None: ...
    def list_jobs(self, project_id: str, *, status: str | None=None, model_role: str | None=None, limit: int=500) -> list[dict[str, Any]]: ...
        # Return the most recent `limit` matching jobs, in chronological order.
    def enqueue_command(self, project_id: str, action: str, *, node_id: str | None=None, payload: dict[str, Any] | None=None, command_id: str | None=None) -> str: ...
        # Append a control command; valid on the read-only web query facade.
    def claim_commands(self, *, limit: int=20) -> list[dict[str, Any]]: ...
        # Claim queued commands for the single runner/writer process.
    def complete_command(self, command_id: str, *, error: str | None=None) -> None: ...
    def list_commands(self, project_id: str, *, status: str | None=None) -> list[dict[str, Any]]: ...

# re-exports: Any, COMMAND_ACTIONS, JOB_KINDS, StoreBase, new_id, utc_now
```

Tables owned (schema after all migrations):

```nai-interface kind="sql-schema" target="nai.store:Store#jobs,commands,events"
CREATE TABLE "commands" ( id TEXT PRIMARY KEY, project_id TEXT NOT NULL, node_id TEXT, action TEXT NOT NULL, payload_json TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')), created_at TEXT NOT NULL, claimed_at TEXT, completed_at TEXT, error TEXT, FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE, FOREIGN KEY (node_id, project_id) REFERENCES nodes(id, project_id) ON DELETE RESTRICT );
CREATE TABLE events ( id TEXT PRIMARY KEY, project_id TEXT NOT NULL, node_id TEXT, job_id TEXT, time TEXT NOT NULL, level TEXT NOT NULL DEFAULT 'info', type TEXT NOT NULL, message TEXT NOT NULL, data_json TEXT NOT NULL DEFAULT '{}', FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE RESTRICT, FOREIGN KEY (node_id, project_id) REFERENCES nodes(id, project_id) ON DELETE RESTRICT, FOREIGN KEY (job_id, project_id) REFERENCES jobs(id, project_id) ON DELETE RESTRICT );
CREATE TABLE "jobs" ( id TEXT PRIMARY KEY, project_id TEXT NOT NULL, node_id TEXT, kind TEXT NOT NULL CHECK (kind IN ( 'intake','clarify','decompose','select_map','interfaces','check_interfaces', 'component_spec','lint','reconcile','contract_stub','author_tests', 'implement','verify','integrate','diagnose','review' )), model_role TEXT NOT NULL CHECK (model_role IN ('reasoner', 'coder')), status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','succeeded','failed','cancelled')), attempt INTEGER NOT NULL DEFAULT 1, input_ref_json TEXT NOT NULL DEFAULT '{}', result_ref_json TEXT, tokens_in INTEGER, tokens_out INTEGER, started_at TEXT, ended_at TEXT, error TEXT, created_at TEXT NOT NULL, UNIQUE (id, project_id), FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE , FOREIGN KEY (node_id, project_id) REFERENCES nodes(id, project_id) ON DELETE RESTRICT );
CREATE INDEX idx_commands_project_status ON commands(project_id, status);
CREATE INDEX idx_commands_status_created ON commands(status, created_at);
CREATE INDEX idx_events_job ON events(job_id);
CREATE INDEX idx_events_node ON events(node_id);
CREATE INDEX idx_events_project_time ON events(project_id, time);
CREATE INDEX idx_jobs_node ON jobs(node_id);
CREATE INDEX idx_jobs_project_status ON jobs(project_id, status);
CREATE INDEX idx_jobs_status_role ON jobs(status, model_role);
CREATE TRIGGER events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
```
