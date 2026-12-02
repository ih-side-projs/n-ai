+++
format_version = 1
id = "nai.app.sched"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:7d668dac1cfce1b8239ebf4684204a561a3863623d4a1b14106030d4c90f69a0", doc = "sha256:c4f8bba8e65256dbb087c2290dad1b121b5a6c574255601d2bdabfebcd763456" }
+++

# Scheduler and runner: design

Threading model: the thread calling `run`/`step` (the main thread) alone touches the `Store`. Handlers run
in a `ThreadPoolExecutor` (or inline when `threaded = False`) and reach the store through `StoreActor`/
`StoreProxy`, which forward each call to the main thread over an inbox, so commands, cancel and heartbeats
stay responsive during a job (`nai/sched/runner.py`, `store_api.py`). `RunnerLock` (flock) enforces one
writer per state dir.

Each `step` drains the inbox, processes commands, refreshes project views, runs planners and
`promote_ready` on `plan_interval_seconds` or when dirty, builds `Cand` lists, and starts jobs up to
`concurrency`. `Batcher.choose` (`pick.py`) returns no-model jobs always, the batch model's jobs unless
capped while another model waits, and switches models only when no model job is running. `Cand.sort_key`
is `(depth, first-seen order, job id)`.

Before a job starts `_start` resolves the budget (`budget_for`: built-in < runner < project settings, times
`input_ref.budget_multiplier`), checks usage and counts an attempt only for `attempt_job_kinds` and only
when the job is not `requeued`. `RunContext` checks budgets and cancellation around every model call;
`_finish_job` maps outcomes to requeue (shutdown, transient server errors with backoff, worker
waiting/infrastructure without burning an attempt) or failure.

`recover` is the X4 repair pass; `_write_health` writes `runner.json` atomically; `windows.py` parses
windows and `--until`, and `commands.py` implements every command action, recording approvals and using
legal transitions only.
