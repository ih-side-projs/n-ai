+++
format_version = 1
id = "nai.app"
parent = "nai"
level = "application"
doc = "functional"
status = "unreviewed"
title = "nai package"
code_paths = ["pyproject.toml"]
overrides = { language = "python" }
hashes = { code = "sha256:f2e638def97c7b165692c51e1877ed4457fc64586a6a28adb3d0c9d1de0ca983", doc = "sha256:d7575210ec8abba54ea1a7b547262378478a3d79dbdf28573d50078626e961a9" }
+++

# nai package

The `nai` Python package implements all of N-AI: pipeline, store, runner, dashboard, workers and tooling.

It reads briefs, specs and configuration, drives the local model server, and writes generated projects
under the output root plus all state in one SQLite store. The rules below hold across every component.

## Requirements
- **X1** Model output consumed by code is constrained to a JSON schema where the server allows it and always validated in Python; failures get at most 3 repair rounds, then the job fails.
- **X2** Context packs, dependency ordering, hashing, size checks, interface coverage and test traceability are plain tested code, never model calls.
- **X3** Tool results are strings; failures start with `ERROR:` and never raise out of the tool layer.
- **X4** Jobs are idempotent or record partial state; after a crash, jobs left `running` return to `queued` on runner start.
- **X5** Every node has configurable attempt, wall-clock and token budgets; exceeding one blocks, fails or escalates the node instead of looping.
- **X6** Every model call records model id, token counts, wall time and whether a model swap preceded it; full prompts and replies are stored as artifacts.
- **X7** Configuration precedence is CLI, then environment, then TOML file, then built-in defaults; secrets never go into the store.
- **X8** Every component has offline pytest suites using a scripted stub model server; the v1 scenarios S1-S6 still pass.
- **X9** Size limits (`max_requirements_per_component`, `max_public_functions_per_component`, `max_components_per_level`, `max_depth`; defaults 8/10/7/4) are configuration, not constants.
- **X10** Prompts live in versioned text files, and each job records the prompt version it used.
