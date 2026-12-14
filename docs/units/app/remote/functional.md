+++
format_version = 1
id = "nai.app.remote"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Remote workers"
code_paths = ["nai/remote/*.py"]
hashes = { code = "sha256:6be0e44036357b2aaf05f0b72f9eebb6dc567da8f22bce2cf3ad21643937bb0d", doc = "sha256:252ccd3a59c2839f97ad87477466c5306f159da34d839cb6cbfafc2fc8f49094" }
+++

# Remote workers

Pull-based build workers: named recipes, content-addressed snapshots, the worker API, routing and the
worker agent.

The Linux orchestrator snapshots a project, queues a `remote_tasks` row for a recipe and waits for a
capable worker; workers heartbeat, long-poll for a claim, download the snapshot and post a result.
`RemoteTarget` implements the execution seam; `routing.target_for` sends `macos` work (and integrations
whose subtree has it) to a worker when `settings.remote.enabled`. A worker executes only recipes from its
own `worker.toml`, with no shell and a scrubbed environment.

## Requirements

No requirement IDs in this unit: remote execution is described here and in `design.md`.
