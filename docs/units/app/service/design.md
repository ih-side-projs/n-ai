+++
format_version = 1
id = "nai.app.service"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:f252d03160a005e02f41b8649e3ed12e7eec43ebb3177ba6646f85fcad15a7fd", doc = "sha256:d729e81f1e25c2df538ba287a2739a2f12751bc471c3c4a68a1a3d58ff4c6d64" }
+++

# Service supervisor: design

`ServiceConfig.from_env` builds settings from `NAI_STATE_DIR`, `NAI_DB_PATH`, `NAI_WEB_*`, `NAI_PYTHON`
and `NAI_SERVICE_REMOTE*`; `--remote-insecure` implies `--remote`. `check_remote_bind` applies the worker
API's non-loopback rule before a child can crash-loop.

`ServiceDaemon` takes an exclusive `flock` on `service.lock` (its holder's death releases it), records live
child pids in `service.children.json`, and builds `ManagedProcess` children (`web`, `runner`, optional
`remote`). `ManagedProcess` owns a log file, crashes, retires after `restart_limit`, backs off linearly,
and resets its budget after `stable_seconds`; `stop` SIGTERMs the process group then SIGKILLs after the
timeout. `dispatch` handles status, logs, restart, stop, exec, jobs and cancel; `spawn_job` runs another
`nai` argv as a supervised job and `_prune_jobs` keeps `job_history` finished jobs.

Control requests are newline-delimited JSON over `service.sock`, created with umask `0177` and chmod
`0600`. `start_detached` re-execs a daemon and `wait_until_ready` waits for the socket; `run_forever`
watches children, prunes jobs and handles signals. The `remote` child runs `nai remote serve`; status
reports `remote_url`. `service.log` also receives lifecycle lines.
