+++
format_version = 1
id = "nai.app.store"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Store"
code_paths = ["nai/store/__init__.py", "nai/store/store.py"]
hashes = { code = "sha256:b082573e7e9a8f436921eefe3390b4ada51c5e78386e2e816a619d024c271d0e", doc = "sha256:c96d1b1fcc8794a228bb152c8b000935fe6f3bff9bc5fa1287df4b27812f7c9f" }
+++

# Store

SQLite persistence for projects, nodes, jobs, commands, artifacts, workers and backups.

The store is the one database behind the runner, dashboard and worker API. It holds project and node
trees, requirements and test records, the job queue, the append-only event log, the control-command
inbox, artifact files, approvals, worker and remote-task rows, and daily backups. `Store` is a facade
over five mixins; each method group is implemented and documented in a sub-unit.

## Requirements

STO-1, STO-2, STO-4, STO-5, STO-6, STO-7 and STO-8 are defined in the store sub-units; STO-3 is in
`nai.app.store.jobs`.
