+++
format_version = 1
id = "nai.app.exec"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:cd29a8c8434d5432a56df6699f038dce3248166c108d2e8ecccf4290caf0c90e", doc = "sha256:6c6ef8c5371b0bffb6447ee78e1bc78d6e38293bc5cd20550f01225d6770f1ff" }
+++

# Command execution: design

`ExecutionTarget` (`nai/exec/target.py`) is a runtime-checkable protocol with `run`, `capabilities`,
`describe` and `close`; `BaseTarget` holds the root, default timeout/cap and notes. `run` never raises for
a failing command; `RunResult.ok` means exit 0 without timeout or cancel. `make_target` resolves
`docker_image` to `DockerTarget` and otherwise `LocalTarget`.

`scrub_env` copies only `ENV_ALLOWLIST` names from `os.environ`, fills `DEFAULT_ENV`, then adds adapter
`extra`/`env_overrides` unless `is_secret` matches `SECRET_PREFIXES`. `OutputCapture` streams chunks to an
optional sink while keeping a head and tail window and a truncation marker. `as_argv` normalises a
command without a shell, while `needs_shell` detects unquoted shell syntax and `shell_argv` builds the
explicit `bash -o pipefail -c` step.

`LocalTarget` starts argv in a new process group, applies `prlimit`/`ulimit`, and runs run-phase commands
under `unshare -rn` when available (recording weaker isolation otherwise); cancellation kills the group.
`DockerTarget` adds `--network none` for run phase, memory/CPU/pids limits, `--cap-drop ALL`,
`no-new-privileges` and a non-root user, and cancels with `docker kill`. Exit codes are `TIMEOUT_EXIT`
(124) and `CANCEL_EXIT` (130). `capabilities()` reports what the target actually enforces.
