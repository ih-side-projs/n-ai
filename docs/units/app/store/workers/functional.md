+++
format_version = 1
id = "nai.app.store.workers"
parent = "nai.app.store"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Workers and remote tasks"
code_paths = ["nai/store/workers.py"]
hashes = { code = "sha256:1232f14ccf37396ae06c8b8fbb4637e67f4298ab6e0871f63b46db21d9886b94", doc = "sha256:94ea07d2741e52fffa4d2322546375e416dde7d5a52f936afe165785386ff13a" }
+++

# Workers and remote tasks

The remote worker registry, bearer-token checks and the remote-task queue.

Owns the `workers` and `remote_tasks` tables. Registers workers with normalised capabilities and a sha256
token digest, resolves bearer tokens in constant time, leases queued tasks to capable workers, extends or
expires leases, and records results or infrastructure failures. `nai remote serve` is the second process
that writes these two tables.

## Requirements

None here; the worker API is the documented exception to STO-3 (`nai.app.store.jobs`).
