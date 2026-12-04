+++
format_version = 1
id = "nai.app.sched"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Scheduler and runner"
code_paths = ["nai/sched/**/*.py"]
hashes = { code = "sha256:eaa96993096bddf5623f55dce08d275ae8c94a8b01739a768461594598d7952c", doc = "sha256:6ae7429bc24a671210946d9b06ece6dcc7e87de32ac20220da920fcf0dfbff12" }
+++

# Scheduler and runner

The single runner process that claims commands and executes queued jobs.

Reads queued jobs and commands, plans work, selects jobs by model affinity and priority,
enforces budgets and windows, and records events, health and model-call artifacts. Handlers reach the
store via a proxy.

## Requirements

- **SCH-1** A long-running `nai run` process polls the store and is the sole model caller and command runner.
- **SCH-2** Jobs batch by model id; one model drains up to `max_consecutive_jobs`/`max_batch_seconds` before a recorded swap.
- **SCH-3** Within a batch, higher tree depth runs first, then older first; concurrency defaults to 1.
- **SCH-4** `approved` nodes become `ready` when the parent contract approves and dependencies are done or healthy enough to author tests; `implement` needs all done.
- **SCH-5** Budgets (attempts, tokens, wall-clock) gate job start and model calls; exhaustion moves the node `blocked` then `failed`, and an owner retry resets it.
- **SCH-6** Commands pause/resume, cancel, retry, approve/reject (recording the doc hash), rerun, reorder, archive, answer intake, edit_doc, mark_stale and set_language; pause finishes the job and cancel kills its process group.
- **SCH-7** Startup requeues `running` jobs, repairs orphan nodes through `stale` to `ready`, returns an unapproved root to `draft`, and records a recovery report.
- **SCH-8** Optional local-time `windows` and a one-off `until` time gate new job starts.
- **SCH-9** `runner.json` publishes state, jobs, models, queue depth, heartbeat and stats; `read_health` marks it alive.
