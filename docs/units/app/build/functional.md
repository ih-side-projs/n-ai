+++
format_version = 1
id = "nai.app.build"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Build pipeline"
code_paths = ["nai/build/__init__.py", "nai/build/plugin.py"]
hashes = { code = "sha256:34a13fa84aa20aced7b2ac9f78e0b262eb920011da3aae7166b41346228e938d", doc = "sha256:8c881437a8cebc715de5c84c40acfd9813f2b3808426da590bd49b7a415b2181" }
+++

# Build pipeline

Scheduler plugin and deterministic planner that drive nodes through stubs, tests, implementation and integration.

`plan` reads every node, job and event of a project from the store on each scheduler tick and creates the next job for each node. `register` installs the build job handlers and the planner into the scheduler runner. The package `__init__` re-exports the public helpers of the sub-units in this component.

## Requirements

- **BLD-9** The planner runs the per-node failure ladder: retry `implement` up to `max_attempts_coder`, then `diagnose` up to `max_attempts_diagnosed`, then one escalated larger-budget `diagnose` and status `escalated`.
- **BLD-10** A `stale` node becomes `ready` only when its dependencies and parent contract allow and `built_hash == content_hash` with all frozen test files present; otherwise it stays stale until design or owner action.
