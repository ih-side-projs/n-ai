+++
format_version = 1
id = "nai.app.build.tenv"
parent = "nai.app.build"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:50f107c99203277b6eb6efd90b6c7263f38578dd96d61faa88735755c61baa9c", doc = "sha256:ba18bc81c5f92d23a4463869d1ba4a39e38d2159da89f434a114bf128fdf8119" }
+++

# Target environments: design

`parse_target_env` reads `project.settings.target_env`, defaults Python and the OS to the host, appends lines from `lockfile_path`, deduplicates preserving order, and returns a frozen `TargetEnv`.

`TargetEnvManager` runs setup commands through an `ExecutionTarget` (a `LocalTarget` when none is supplied). `ensure_env` rejects each unpinned requirement, computes a sha1 fingerprint of version/packages/offline/wheelhouse, and returns early when `.nai/venv` exists and `.nai_env_hash` matches. Otherwise it creates the venv with the requested `pythonX.Y` (falling back to the host, else `TargetEnvError`), installs packages with `--no-index --find-links` in offline mode, adds `--require-hashes` when every pin is a hash pin, then writes the marker.

`command_argv` applies the venv to `pytest`/`python` heads and exports `PATH` plus `PYTHONWARNINGS`; a `Command` marked `shell` is passed to `shell_argv`. Allowlist entries become `default:<message>::` filters, in the message slot, so they suppress escalation without breaking Python's parse of the filter. `command_argv_for_string` splits plain commands and turns shell syntax into an explicit shell step.

`run_lint_gate` prefers a venv-local `ruff`/`mypy`/`pyright` over PATH, runs Ruff with `lint_rules`, then the first available type checker (`type_checker="auto"` tries mypy then pyright), and caps findings. `detect_stale_api` maps error lines to pinned package names by module root.
