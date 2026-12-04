+++
format_version = 1
id = "nai.app.store.backup"
parent = "nai.app.store"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Backups and export/import"
code_paths = ["nai/store/backup.py"]
hashes = { code = "sha256:4047e6b4fc1462ed38691b6ab4f0a62ab8ad090f8c62f5b73adb38af0c6ac703", doc = "sha256:fc2ee3592a6fcf4b118c0c0fe852809017427f4ec857946858919e131f4281e3" }
+++

# Backups and export/import

Daily database backups and project export/import bundles.

Copies the SQLite database into `backup_dir` once per UTC day and prunes to the newest `backup_keep`
files. Exports one project to a directory or zip (database rows as JSON, manifest-tracked tree files and
artifact bytes) and imports it again with every primary key remapped and the tree rebuilt in the target
workspace.

## Requirements

- **STO-7** A project can be exported to a single folder or zip (rows as JSON, tree files and artifacts) and re-imported on another machine with new ids and a rebuilt workspace tree.
- **STO-8** A daily automatic backup copies the database file into the configured directory, keeps the last N copies, and refreshes same-day after writes.
