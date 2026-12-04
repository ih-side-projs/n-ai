+++
format_version = 1
id = "nai.app.store.projects"
parent = "nai.app.store"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Projects and nodes"
code_paths = ["nai/store/projects.py"]
hashes = { code = "sha256:489b309edfe8f72980263c9a9259ae8d3eaf5ce2602738d57ebc65682c2348ab", doc = "sha256:12fea53caddf2531da9eede91d4fa7244c60e88a0e9b3e43b7bc0a70c8ce7ed1" }
+++

# Projects and nodes

Project and node lifecycle, dependency validation, content hashing and the status machine.

Works on `projects`, `nodes`, `node_dependencies`, `requirements` and `test_records` rows. Creates a
project tree at `<output_root>/<slug>` with a marker and manifest, validates that dependencies are
siblings in the same project, computes STO-5 hashes recursively, and applies every node status change
through one transition function that also writes the audit event.

## Requirements

- **STO-4** Node status transitions are enforced in one function: the allowed edges include `blocked` from `ready`/`running`/`verifying`, `stale` from every status, and `done` sets `built_hash = content_hash`; a rejected transition writes a warning event and raises `InvalidTransition`.
- **STO-5** `content_hash` is recomputed whenever a node's spec, contract, settings or dependencies change and uses each dependency's contract (interface) hash; changed hashes mark non-design nodes `stale` transitively in the same transaction.
