+++
format_version = 1
id = "nai.app.store"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:b082573e7e9a8f436921eefe3390b4ada51c5e78386e2e816a619d024c271d0e", doc = "sha256:59d3f8b09da0b99c44b5c8e74289755a6fd4018acc92d8edab371266d51c489e" }
+++

# Store: design

`Store` in `nai/store/store.py` inherits `ProjectsMixin`, `JobsMixin`, `ArtifactsMixin`, `WorkersMixin`
and `BackupMixin`, all of which subclass `StoreBase` (`nai/store/_base.py`). The facade keeps the
historical import surface: `nai/store/__init__.py` exports `Store`, the error classes and the hashing
helpers, and `store.py` re-exports every module-level name the old monolith had.

Method groups: connection, migrations and events in `base`; projects, nodes, dependencies, hashing and
status transitions in `projects`; jobs and the command inbox in `jobs`; artifacts, approvals, model
profiles and tool definitions in `artifacts`; workers and remote tasks in `workers`; backups and
export/import in `backup`.

`read_only=True` opens the connection with `mode=ro` and `PRAGMA query_only=ON`, so the dashboard only
queries. The single exception is `JobsMixin.enqueue_command`, which opens a short-lived writable
connection to append a row to `commands`. The runner is otherwise the only writer (STO-3); `nai remote
serve` is a second, narrow writer for `workers` and `remote_tasks` only (see `nai.app.store.workers`).

No module imports `nai.store.store` at runtime for the mixins; each sub-unit imports only `StoreBase`,
`_common` helpers and its own dependencies.
