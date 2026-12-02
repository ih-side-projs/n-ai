+++
format_version = 1
id = "nai.app.spec"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Spec pipeline"
code_paths = ["nai/spec/**/*.py", "nai/spec/prompts/*.txt", "nai/spec/schemas/*.json"]
hashes = { code = "sha256:d23b6cd08b783ac6c207bcfeda08aebaca6b427f5a8453d7db09ddd7c48ebb7a", doc = "sha256:772f753f3b0e697a45270b72aced8142ac25589438df5ed7f164e223a175051a" }
+++

# Spec pipeline

The spec pipeline stages, registered as scheduler plugins and run from intake to linted component specs.

Turns a brief into a node tree, contracts and markdown specs through versioned prompts and JSON-schema
output; checkers and lint validate them.

## Requirements

- **SPEC-1** Each stage is a job kind with a versioned prompt, JSON schema and repair budget; decompose resolves dependency names to sibling ids and component_spec moves the node to `awaiting_approval`.
- **SPEC-2** Spec files are written through the layout: `specs/<node-path>/SPEC.md`, `specs/<node-path>/interfaces.json` and the root `contract.json`.
- **SPEC-3** Interface checks report unknown actors/callees, missing calls, producer/consumer gaps, unknown entities, unused components, cycles, naming and platform isolation.
- **SPEC-4** Lint checks required sections, unique R/E ids, vague words, a non-empty example, dependency agreement and requirement/function caps.
- **SPEC-5** `schemas.py` is the source of truth; `schemas/*.json` and `contract.json` are generated from it and stage 4 uses them for structured output and validation.
- **SPEC-6** The dashboard edits a saved spec; saving updates `spec_text`, recomputes hashes (staling dependents) and records `node.spec_edited`.
- **SPEC-7** Structured intake asks up to five questions; clarify records assumptions and flags unsupported languages; forced design folds answers into the root brief.
- **SPEC-8** `component_spec` records its requirement count and lint its findings, so EVAL-4 can measure reliably specifiable sizes.
