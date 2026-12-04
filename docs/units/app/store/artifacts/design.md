+++
format_version = 1
id = "nai.app.store.artifacts"
parent = "nai.app.store"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:a5967ca3e2a6c286bde6785f57eb6fe9c42d821740ed11df44c7c5a0f6943dbe", doc = "sha256:7e4a379cb1994bb06e46015a327d24fdf9331491a0cc2f8a25e8bff7b52132e4" }
+++

# Artifacts, approvals and registries: design

`add_artifact` checks the kind against `ARTIFACT_KINDS`, resolves the project's workspace, and writes
`.nai/artifacts/<node_id or "project">/<artifact_id>-<safe filename>`. The filename is reduced to
`[A-Za-z0-9._-]`; the resolved destination must stay inside the workspace. The write is
temp-file-then-`replace`, the sha1 is recorded, and `artifact.created` carries the id, path and digest.
`list_artifacts` returns rows (paths stay workspace-relative).

`add_approval` checks the stage (`component-map`, `interfaces`, `component-spec`, `escalation`) and
decision (`approved`, `rejected`, `edited`), inserts an `approvals` row (with the reviewed doc's `doc_hash`/`doc_text`
when given, migration 0011) and records `approval.recorded`.
Approvals are node-scoped only; there is no cascade here. `save_model_profile` and `register_tool_def`
upsert by name, validating `swap_cost_seconds >= 0`, `side_effects` in `{none, writes-outputs}` and a
positive timeout.
