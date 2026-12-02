+++
format_version = 1
id = "nai.app.spec"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:d23b6cd08b783ac6c207bcfeda08aebaca6b427f5a8453d7db09ddd7c48ebb7a", doc = "sha256:e37914582631fc8e9cd6408049cab7d5d528483b6d8f55b8e55186133a1070ad" }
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

Spec and contract writers go through `layout`: `_write_spec_file` writes
`specs/<node-path>/SPEC.md`, `_write_contract` writes `interfaces.json` and, for the root,
`contract.json`; both record the manifest. `checkers.check_interfaces` and `lint_spec` are pure code.
