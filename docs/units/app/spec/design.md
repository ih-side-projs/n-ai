+++
format_version = 1
id = "nai.app.spec"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:d57283c37d81db086648c21d20690faae4bf4d3bffbceeca4b48cf4f2460b928", doc = "sha256:15b11a3752b24550f26453068d2aee731f12283e604e7a3fdc58caffa669ae9e" }
+++

# Spec pipeline: design

`plugin.register` registers nine handlers (`intake`, `decompose`, `select_map`, `interfaces`,
`check_interfaces`, `component_spec`, `lint`, `reconcile`, `clarify`) and one planner. `plan` runs once
per project: structured intake gates everything until `intake_complete`; then it repairs missing
component children, and for each node with no active job it queues the next stage from the node's kind
and status (`draft` → clarify/decompose → interfaces; application nodes get their own functional spec
and contract; components wait for the application contract; `approved`/`ready` → component_spec,
interfaces for parents, then lint). Application and project levels are functional only; the language is
chosen per application.

Model stages call `_call_structured`, which loads a versioned prompt (`prompts.get_prompt`) plus the
supported-language block and validates output with the draft-07 schema in `schemas.py`. Repair loops are
bounded by `MAX_REPAIR_ROUNDS`; `select_map` is skipped with fewer than two candidates and `reconcile`
with no sibling specs. `handle_decompose` may return `applications[]`: each becomes an `application`
node with its own language, platform and components, while a single application's components stay
children of the root and its language persists to the project.

Specs and contracts are written only to the store; the store regenerates the unit docs (Phase 6: docs
are canonical). `plan()` first re-ingests docs edited outside the runner (`nai.docs.ingest.sync_project`),
and lint reads the functional doc from disk. `checkers.check_interfaces` and `lint_spec` are pure code.
