+++
format_version = 1
id = "nai.app.store.artifacts"
parent = "nai.app.store"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:00de7401dddb81928b6916c5fbe8dadb52707cdf0117df6f1f714d703de361ef", doc = "sha256:c1b88f0a54c2fdf8e4cb430a497a1e044c368ae572c72084b1489cc74e8cd2f1" }
+++

# Artifacts, approvals and registries: design

`add_artifact` checks the kind against `ARTIFACT_KINDS`, resolves the project's workspace, and writes
`.nai/artifacts/<node_id or "project">/<artifact_id>-<safe filename>`. The filename is reduced to
`[A-Za-z0-9._-]`; the resolved destination must stay inside the workspace. The write is
temp-file-then-`replace`, the sha1 is recorded, and `artifact.created` carries the id, path and digest.
`list_artifacts` returns rows (paths stay workspace-relative).

`add_approval` checks the stage (`component-map`, `interfaces`, `component-spec`, `escalation`) and
decision (`approved`, `rejected`, `edited`), inserts an `approvals` row and records `approval.recorded`.
Approvals are node-scoped only; there is no cascade here. `save_model_profile` and `register_tool_def`
upsert by name, validating `swap_cost_seconds >= 0`, `side_effects` in `{none, writes-outputs}` and a
positive timeout.
