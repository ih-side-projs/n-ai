+++
format_version = 1
id = "nai.app.store.base"
parent = "nai.app.store"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Store core: connection, migrations, events"
code_paths = ["nai/store/_base.py", "nai/store/_common.py", "nai/store/hashing.py", "nai/store/errors.py", "nai/store/migrations/*.sql"]
hashes = { code = "sha256:7dd434dbbb481dfa4b2c855ff7966083044de65a2cf0f67954dd97405566fbf6", doc = "sha256:e86fbb1132b484dc2b7076d141d2c04c8f6d862ff1b48c306cbc5b6f0f8e32b1" }
+++

# Store core: connection, migrations, events

The database connection, numbered schema migrations, shared helpers and the append-only event log.

`StoreBase` opens SQLite (read-only, or a WAL writer), applies the bundled numbered SQL migrations at
startup, backfills layout columns for older files, and offers the `BEGIN IMMEDIATE` transaction helper
and `record_event`. `_common` holds the status/kind/action constants, JSON-column decoding, timestamp
arithmetic, language validation and tree helpers; `hashing` defines the STO-5 hash; `errors` defines the
exception hierarchy.

## Requirements

- **STO-1** The migrated schema implements section 4's entities with foreign keys enforced and indexes on node `(project_id, status)`, job `(status, model_role)` and event `(project_id, time)`.
- **STO-2** Numbered SQL migrations apply in order at startup; the applied version is stored, gaps and a database newer than the package are refused, and downgrade is unsupported.
