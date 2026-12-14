+++
format_version = 1
id = "nai.app.service"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Service supervisor"
code_paths = ["nai/service/*.py"]
hashes = { code = "sha256:f252d03160a005e02f41b8649e3ed12e7eec43ebb3177ba6646f85fcad15a7fd", doc = "sha256:376c9df15e753e36864f172cfae504f338c78d313e5e7bb31d527ddaabef7892" }
+++

# Service supervisor

Supervises the web dashboard, the runner and an optional worker-API child from one state directory.

Owns `service.sock`, `service.pid`, `service.lock`, `service.children.json` and per-child logs under the
state directory. Starts, watches, restarts and stops the `web`, `runner` and opt-in `remote` children,
answers JSON control requests on the Unix socket, submits ad-hoc `nai ...` jobs, reaps orphans after a
crash and publishes status.

## Requirements

No requirement IDs in this unit: the supervisor's behaviour is described here and in `design.md`.
