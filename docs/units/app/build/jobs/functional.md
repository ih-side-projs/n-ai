+++
format_version = 1
id = "nai.app.build.jobs"
parent = "nai.app.build"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Build job handlers"
code_paths = ["nai/build/jobs/*.py", "nai/build/prompts.py", "nai/build/prompts/*.txt"]
hashes = { code = "sha256:90f942162cb533722a4e255a8327cd6105a0562a74b0302a9b046c175d812670", doc = "sha256:90adb754155cb28bba252618cb42a2570bb37f5ac87257c56e462c7d992d5115" }
+++

# Build job handlers

Handlers for every build stage, from contract stubs and frozen tests to implementation, verification and integration.

Each handler receives the scheduler job context (store, project, node, job, workspace, LLM client), reads the node's spec, parent contract and job inputs, and returns a `JobResult`. Handlers write files through the workspace and record manifests, test records, artifacts and events; prompts load by name and version from `nai/build/prompts/`.

## Requirements

- **BLD-3** `author_tests` authors tests from the spec and contract only, validates that they fail against the unimplemented stubs, then freezes them with a sha1 `frozen_hash`, read-only mode and a `TestRecord`.
- **BLD-5** `implement` runs the coder with the context pack, the node's writable globs and its tool allowlist, rejects protected-file modification, and runs an adapter syntax pre-check.
- **BLD-6** `verify` passes only when frozen test hashes match, traceability passes, the test command exits 0 with tests executed, the workspace gate holds and the lint gate passes.
- **BLD-7** Once every child of a parent is `done`, an `integration` node runs the parent's scenario tests; integration proceeds bottom-up and a passing root integration marks the project `done`.
- **BLD-11** When enabled, `review` sends finished code to the reasoner; mismatches become new failing tests or change requests, never direct edits.
- **BLD-12** Root integration also runs the project's configured `test_cmds`; all must exit 0 before the project is marked `done`.
