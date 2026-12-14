+++
format_version = 1
id = "nai.app.store.jobs"
parent = "nai.app.store"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Jobs, commands and events"
code_paths = ["nai/store/jobs.py"]
hashes = { code = "sha256:f48dcb821ec9fdfb9910cdabc2ec09ebe9cc5bb718ae750d1ec8b6a7416d4fd3", doc = "sha256:dc28d75d3e9f6dcc13afa10bf58acad61777d1b5f07c51402b2ae5bf043642a5" }
+++

# Jobs, commands and events

The job queue, the control-command inbox and event queries.

Owns `jobs` and `commands` rows and reads the append-only `events` table. Jobs are created queued and
updated by the runner; commands are appended by the dashboard (through a read-only store) and claimed by
the runner, which marks them succeeded or failed. Event and job listings return the most recent window in
chronological order.

## Requirements

- **STO-3** One writer process (the scheduler/runner) writes; the web server opens the database read-only for queries and appends control commands to `commands` for the runner to claim, and `nai remote serve` writes only `workers`/`remote_tasks` rows.
