+++
format_version = 1
id = "nai.app.spec"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Spec pipeline"
code_paths = ["nai/spec/**/*.py", "nai/spec/prompts/*.txt", "nai/spec/schemas/*.json"]
hashes = { code = "sha256:de0f0636ddb1260f575fb79e6a2d062621093040f2c196c6d86b2f1fa6b9f304", doc = "sha256:406ce5b005d1d284f08d83fa9640c668787004c9ea29442565c58465cdc1c6f4" }
+++

# Spec pipeline

The spec pipeline stages, registered as scheduler plugins and run from intake to linted component specs.

Turns a brief into a node tree, contracts and markdown specs through versioned prompts and JSON-schema
output; checkers and lint validate them.

## Requirements

- **SPEC-1** Each stage is a job kind with a versioned prompt, JSON schema and repair budget; decompose resolves dependency names to sibling ids and component_spec moves the node to `awaiting_approval`.
- **SPEC-2** A node's spec and contract live in its unit docs under `specs/<node-path>/`; docs edited outside the runner are re-ingested before planning.
- **SPEC-3** Interface checks report unknown actors/callees, missing calls, producer/consumer gaps, unknown entities, unused components, cycles, naming and platform isolation.
- **SPEC-4** Lint checks required sections, unique R/E ids, vague words, a non-empty example, dependency agreement and requirement/function caps.
- **SPEC-5** `schemas.py` is the source of truth; `schemas/*.json` and `contract.json` are generated from it and stage 4 uses them for structured output and validation.
- **SPEC-6** The dashboard edits a saved spec; saving updates `spec_text`, recomputes hashes (staling dependents) and records `node.spec_edited`.
- **SPEC-7** Structured intake asks up to five questions; clarify records assumptions and flags unsupported languages; forced design folds answers into the root brief.
- **SPEC-8** `component_spec` records its requirement count and lint its findings, so EVAL-4 can measure reliably specifiable sizes.
