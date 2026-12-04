+++
format_version = 1
id = "nai.app.build.jobs"
parent = "nai.app.build"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:90f942162cb533722a4e255a8327cd6105a0562a74b0302a9b046c175d812670", doc = "sha256:d9ea55021386a407b850e83960d93631a891ef0ad44377809ed46a59ce5968e8" }
+++

# Build job handlers: design

One module per job (`contract_stub`, `author_tests`, `implement`, `integrate`, `verify`, `review`) plus `_common`, `remote` and `coder`. `jobs/__init__.py` re-exports the handlers and is the monkeypatch seam: `implement`/`integrate` resolve `_run_coder` through the package at call time.

Every handler starts with `ctx.check()` and `_ensure_running`, then resolves the node's adapter with `_adapter_for` (per-application selection) and the workspace with `_node_workspace` (an application's code lives under `apps/<app>/`). `_guard_manifest` fails a job if a tracked file was hand-edited. Commands run through `_command_argv`/`_run_argv`; Python is wrapped in its venv with deprecation warnings as errors.

`contract_stub` writes `adapter.render_stub` files, regenerates adapter-owned manifests, and validates the module imports. `author_tests` builds a prompt from requirements/contract only, asks for structured JSON up to four rounds until the tests run and fail on the stub marker, then freezes and records them. `implement` assembles the pack, refuses to run when it exceeds the budget, runs the coder under a `PathPolicy`, compares protected-file hashes before/after, and pre-checks syntax. `integrate` lets the coder write only the wiring module and optionally records a consult transcript. `verify` checks frozen hashes and traceability first, runs tests and lint, treats `no_tests` as failure, emits `build.stale_api` events, and handles root final acceptance. `review`/`diagnose` use structured schemas from `build.structured`.
