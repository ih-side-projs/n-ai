+++
format_version = 1
id = "nai.app.store.jobs"
parent = "nai.app.store"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:f48dcb821ec9fdfb9910cdabc2ec09ebe9cc5bb718ae750d1ec8b6a7416d4fd3", doc = "sha256:423628316b047c177ff03b2577fc9572f45b0c6ef4eb98c3208756b9c9b6e24a" }
+++

# Jobs, commands and events: design

`create_job` checks the kind against `JOB_KINDS` and the role against `{reasoner, coder}`, inserts a
`queued` row and records `job.queued`. `update_job` allowlists the writable columns, validates job status
and JSON-encodes `input_ref`/`result_ref`; unknown fields raise. `get_job`/`list_jobs` decode both refs.
`list_jobs` and `list_events` select the newest `limit` rows (`ORDER BY ... DESC LIMIT`) and then re-sort
chronologically, so a long project still shows recent state to callers restoring pause or budget data.

`enqueue_command` validates the action against `COMMAND_ACTIONS` and appends a `queued` row. On a
read-only `Store` it uses a temporary writable connection with `BEGIN IMMEDIATE`; this is the one write
the dashboard may perform. `claim_commands` selects the oldest queued rows in one transaction, sets them
`running` with `claimed_at`, and returns them decoded; `complete_command` sets `succeeded`/`failed`,
`completed_at` and `error`, and records `command.completed` (level `error` on failure). Commands carry a
project and optional node id, a payload and a status, but never a writer-side effect beyond the
`command.completed` event.
