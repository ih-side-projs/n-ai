+++
format_version = 1
id = "nai.app.store.backup"
parent = "nai.app.store"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:0896a4e44be29e5ad5290c528e466537f2e4a76a241d7e8f6d09536618cda8e7", doc = "sha256:6ddcc586d7e2ef65e115d4c0ef5e2fddccf0ea7318b79cfc38e3b4cc95712ffa" }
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
and restores `specs/<node-path>/SPEC.md`, `interfaces.json` and `contract.json`, then writes a fresh
manifest. Any failure removes a workspace it created.
