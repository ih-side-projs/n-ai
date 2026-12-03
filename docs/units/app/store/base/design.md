+++
format_version = 1
id = "nai.app.store.base"
parent = "nai.app.store"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:4d8d3c9ff3f331a34fc6fb23bded11b7de96ec38ae8039e7566e49df9947e3e1", doc = "sha256:ee66cbc882b33ca7ad910b1961ccacb0e2b454491554f04914baa12594adece9" }
+++

# Store core: connection, migrations, events: design

`StoreBase.__init__` resolves `db_path`, enables `foreign_keys` and `busy_timeout`, and for a writer sets
WAL, `synchronous=NORMAL`, runs `_migrate`, then takes the first daily backup and starts a daemon thread
that calls `backup_if_due` every 60 s. `read_only` uses `mode=ro` plus `query_only`; a missing file is an
error. `allow_thread_sharing` relaxes sqlite3's thread check for the worker API only.

`_migrate` sorts `[0-9][0-9][0-9][0-9]_*.sql`, refuses a schema version newer than the package or a gap
in the numbering, and runs each file in its own transaction. Migrations that contain
`PRAGMA FOREIGN_KEYS=OFF` (table rebuilds) toggle it off before `BEGIN` and restore it after.
`_execute_sql_script` splits on complete statements so no implicit commit happens. At version 6
`_backfill_layout` fills `slug`/`output_root` deterministically and writes missing markers/manifests.

`_transaction` issues `BEGIN IMMEDIATE` and rolls back on any exception. `_insert_event` is the shared
audit writer; the `events_no_update`/`events_no_delete` triggers make the table append-only. `_common`
decodes JSON columns without raising, normalises capabilities, validates a language id (empty means
"undecided"), and builds the content hash from spec text, canonical contract JSON, dependency interface
hashes and the parent contract (`hashing.content_hash`). `hashing.canonical_json` rejects NaN.
