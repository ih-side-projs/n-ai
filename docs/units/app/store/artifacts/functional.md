+++
format_version = 1
id = "nai.app.store.artifacts"
parent = "nai.app.store"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Artifacts, approvals and registries"
code_paths = ["nai/store/artifacts.py"]
hashes = { code = "sha256:00de7401dddb81928b6916c5fbe8dadb52707cdf0117df6f1f714d703de361ef", doc = "sha256:b7556c2e9ab8f89d16030514a83e574c2873f9f2e527a7897a2e74e30970318e" }
+++

# Artifacts, approvals and registries

Artifact files, approval records, model profiles and tool definitions.

Stores artifact bytes under the project workspace's `.nai/artifacts/` directory and keeps their path and
sha1 in the `artifacts` table, records approval decisions per node and stage, and upserts model profiles
and tool definitions used by the runner and the tool registry.

## Requirements

- **STO-6** Prompts, responses, spec files and code are stored as artifacts on disk under the project workspace in `.nai/artifacts/`; the database holds their path and sha1.
