+++
format_version = 1
id = "nai.app.core.workspace"
parent = "nai.app.core"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Workspace, command runner and verification gate"
code_paths = ["nai/workspace.py", "nai/runner.py", "nai/gate.py", "nai/policy.py", "nai/gitcp.py"]
hashes = { code = "sha256:4df62e83678624cbdf47e571e700d682c4965c16d46412b13881a0ca405f17ed", doc = "sha256:79fa5aaa01a3fce908d29f99107814eeb4b894664f7a7e9a4b794c37fb517f33" }
+++

# Workspace, command runner and verification gate

Confined workspace file tools, command execution, the verification gate, path policy and git checkpoints.

`Workspace` resolves paths under its root, offers read/write/edit/list and `run_command` as model tools, and
wraps a `CommandRunner` over one `ExecutionTarget`. A per-job `JobContext` installs the writable/read-only
`PathPolicy`, the node test command and the checkpoint identity. `VerificationGate` decides whether work may
finish as verified; `GitCheckpoint` records commits tagged by node and job kind.

## Requirements

- **CORE-3** A job's `PathPolicy` restricts `write_file`/`edit_file` to writable globs minus read-only globs, returning `ERROR: path not writable for this job: <path>`; reads are unrestricted.
- **CORE-4** `VerificationGate` keeps a node scope requiring that node's test command(s), records each pass against the command and the workspace fingerprint, and keeps v1 auto-detection for the default scope.
- **CORE-5** Git checkpoints use the message `<node>: <job kind> attempt <n>`, so `GitCheckpoint.find`/`restore` can locate and restore a node's state.
- **CORE-6** Commands run in local or Docker mode through one `ExecutionTarget`; Docker paths `/work` and `/work/<path>` map to the workspace root.
