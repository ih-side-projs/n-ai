+++
format_version = 1
id = "nai.app.build"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:19fe5e5e29441d4f52c8cd2efa3c8c4d819d472c6aa68126c1ec44d31a814d8a", doc = "sha256:43b4a2aaf5724e03d267958851db69a022d8f3d94fc9b288c7bdf62ac008eaa1" }
+++

# Build pipeline: design

`plan` (`nai/build/plugin.py::plan`) is deterministic and idempotent: it never trusts a stale in-memory view, it re-reads nodes, jobs and events, and it skips a node with an active job. It walks the tree breadth-first with `_all_project_nodes`.

Before planning, `_ensure_integration_nodes` creates one `integration` child for each parent whose non-integration children are all `done`, except a parent whose children are all applications. The new node inherits the parent's spec and contract, and is advanced to `ready` directly because STO-4 allows the inherited approval.

For each node the planner, in order: promotes `approved`/`stale` nodes (with `_deps_done`, `_parent_contract_approved` and `_can_fast_verify`); handles `escalated` (queues the one escalated diagnose pass); applies the failure ladder to `failed`; queues the optional `review` for done leaves; then drives `ready`/`running` leaves and integration nodes through `contract_stub`, `author_tests`, `implement`/`integrate`, `verify`. `_has_succeeded_for_hash` looks for any successful job for the node's current `content_hash`, not only the newest row.

Sub-components: `jobs` owns the handlers, `context` the context pack and stubs, `tenv` the target environment, and `quality` escalation and traceability. `register` registers seven job kinds and the planner.

Edge cases: a leaf is a `component` with no children; the ladder counts only jobs after the last `build.escalation_resolved` or `build.test_reauthor_approved` event; an over-budget context pack fails the node with `needs_decomposition` and the planner escalates it instead of retrying.
