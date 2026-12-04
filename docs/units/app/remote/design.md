+++
format_version = 1
id = "nai.app.remote"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:6be0e44036357b2aaf05f0b72f9eebb6dc567da8f22bce2cf3ad21643937bb0d", doc = "sha256:42feebc7af31a8097028d311486ce01592ecfda1eb689d83808a693e418364ee" }
+++

# Remote workers: design

`recipes.py` is the shared registry: each `RecipeSpec` names allowed parameters (with choices), required
capabilities and a timeout. `validate_params` normalises and rejects unknown/out-of-range values on both
sides, and `render_argv` fills a worker's argv template.

`snapshots.snapshot_tree` archives a project deterministically (sorted paths, mtime 0, fixed owner/mode)
minus `snapshot_ignore`, so the sha256 is a content address; `default_snapshot_dir` is `<db dir>/snapshots`
where both the runner and `nai remote serve` look. `extract_snapshot` rejects absolute paths, `..`, links,
devices and oversized archives.

`RemoteTarget.run` snapshots, calls `create_remote_task`, then polls `get_remote_task`, expiring leases and
honouring cancellation and a per-command budget. No capable worker raises `WorkerUnavailable`; a lost
lease or failed task raises `InfrastructureError`, both requeued without an attempt.

`server.create_worker_app` exposes `/worker/v1/health|heartbeat|claim|snapshot/<sha>|result`, authenticates
the bearer token with `worker_for_token`, and long-polls `claim`. `worker.WorkerAgent` heartbeats in a
background thread, replaces its work directory per snapshot except cache dirs, runs the recipe with
`run_process`, and reports the outcome. Routing requires `settings.remote.enabled`; a wrong platform runs
locally otherwise, and a required-but-unconfigured remote target raises rather than falling back.
