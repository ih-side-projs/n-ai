+++
format_version = 1
id = "nai.app.core.workspace"
parent = "nai.app.core"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:4df62e83678624cbdf47e571e700d682c4965c16d46412b13881a0ca405f17ed", doc = "sha256:12a93072afa2ff0f9dcf5970733ca51263520d299d241bf7beb379693f98105e" }
+++

# Workspace, command runner and verification gate: design

`Workspace.resolve` maps Docker `/work` paths back to relative ones and then uses `paths.resolve_within`,
so symlinks cannot escape. Writes check the current `PathPolicy` first, update `touched`, and
`gate.invalidate_all()` on every write or edit. `job_context` swaps `self.job`, declares the node's test
command on the gate when both are present, and restores the previous context afterwards.

`policy.py` compiles globs (`*` one segment, `**` zero or more, `?`, `[..]`, trailing `/` = everything
below) with an LRU cache. A write is allowed iff a writable glob matches and no read-only glob does.

`gate.py` keeps `_default` plus per-scope `_Scope`s. `counts_as_test` rejects a non-zero exit, non-test
commands in auto mode (`NOT_TEST_RE`), `|| true`-style masks and zero-test output; with required commands it
matches by substring. `record_pass` stores the command keys and the tree fingerprint (path, size, mtime).
`problem` reports a missing command or a fingerprint change since the pass.

`runner.py` delegates to the target, merges `extra_env`, and records a gate pass from the caller's command
text (a shell step) or rendered argv; `run_command` keeps the model-facing string API. `gitcp.py` ignores
all git failures, writes a `.gitignore` on first init, finds commits by message prefix, and restores with
`read-tree --reset -u` (HEAD does not move; the next checkpoint records the restore).
