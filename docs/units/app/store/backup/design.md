+++
format_version = 1
id = "nai.app.store.backup"
parent = "nai.app.store"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:3eb1e549dd60c797329331b60c4d725ec7b737abb8a06f20b20444126028065e", doc = "sha256:9a0f339c9531b064224542b30a41ddf880029bf23cfa9a4b37e74b9adb636d62" }
+++

# Backups and export/import: design

Backups use the sqlite3 backup API into `nai-<YYYYMMDD>.sqlite3`. `backup_if_due` writes
`nai-<day>.meta.json` with the source database/WAL size and mtime signature; on the same day it returns
`None` when the signature is unchanged, otherwise it refreshes the daily file. Other same-day writes get
a timestamped suffix. `_prune_backups` keeps the newest `backup_keep` matching `nai-*.sqlite3` and their
`.meta.json`. `StoreBase` calls this on open and from a 60 s daemon thread.

`export_project` stages a manifest (`format nai-project-export`, version 1), per-table row lists,
artifact bytes verified against their sha1, and every manifest-tracked tree file except `.nai`/`.git`,
the marker and the manifest; it then moves the stage to the destination or zips it. `import_project`
reads through `_BundleReader` (directory or zip, rejecting escaping members), validates settings and the
one project row, maps every primary key to a new id, inserts rows in dependency order, writes artifacts
then regenerates every node's unit docs (`refresh_unit_docs`) and writes a fresh
manifest; doc review status is not carried across (the docs are rebuilt from the rows). Any failure removes a workspace it created.
