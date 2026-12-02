+++
format_version = 1
id = "nai.app.store.workers"
parent = "nai.app.store"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:1232f14ccf37396ae06c8b8fbb4637e67f4298ab6e0871f63b46db21d9886b94", doc = "sha256:b425ff006f543f5f1937bad214404ea6a8c95b9e832ba3e0b55d5861ff2d5ed4" }
+++

# Workers and remote tasks: design

Tokens are stored as `hash_worker_token(token)` (sha256 hex). `worker_for_token` hashes the candidate and
compares it with `hmac.compare_digest` against every non-revoked row, so timing leaks neither a near
match nor which worker matched. Capabilities are lowercased, stripped and de-duplicated on write and on
comparison. `online_workers` uses a `last_seen` cutoff (`lease_seconds` before `now`).

`claim_remote_task` runs `_expire_remote_tasks` and the selection inside one `BEGIN IMMEDIATE`
transaction: it takes the oldest queued task whose `required_caps` are a subset of the worker's, sets it
`claimed` with a lease, and returns it. Two pollers can never get the same task. `heartbeat_remote_task`
extends a claimed lease and reports `cancel` for a cancelled task; `finish_remote_task` accepts a result
only from the leasing worker on a claimed task; `fail_remote_task` prefixes the error with
`infrastructure:`. `_expire_remote_tasks` increments `redeliveries`, requeues, and at
`max_redeliveries` fails the task as an infrastructure error.
