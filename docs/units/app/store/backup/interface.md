+++
format_version = 1
id = "nai.app.store.backup"
parent = "nai.app.store"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.layout", "nai.app.store.base"]
interface_source = "code"
hashes = { code = "sha256:0896a4e44be29e5ad5290c528e466537f2e4a76a241d7e8f6d09536618cda8e7", doc = "sha256:06c15de9ad1d05017bd576a23100fcdb6acdf895f9b713aa8a73d69c3b3baccc" }
+++

# Backups and export/import: interface

Exposes backups (`backup_now`, `backup_if_due`) and bundles (`export_project`, `import_project`). Uses
`nai.app.core.layout` and `nai.app.store.base`.

Backups copy the database out to `backup_dir`. Export writes rows, tree files and artifacts to a
directory or zip; import reads the same shape, remaps ids and writes a new workspace tree, returning the
new project id. `_BundleReader` keeps bundle access confined to the source root.

```nai-interface kind="python-api"
# nai/store/backup.py
class BackupMixin(StoreBase):
    # Daily snapshots plus project export, import and bundle reading.
    def backup_now(self, *, today: str | None=None) -> Path: ...
    def backup_if_due(self, *, today: str | None=None) -> Path | None: ...
    def export_project(self, project_id: str, destination: str | Path) -> Path: ...
        # Export one project to a directory or `.zip` archive.
    def import_project(self, source: str | Path, *, workspace_path: str | Path | None=None, project_id: str | None=None) -> str: ...
        # Import a directory or zip project bundle, remapping all primary ids.

# re-exports: Any, ExportImportError, Path, StoreBase, StoreError, TYPE_CHECKING, canonical_json, datetime, layout, manifest, new_id, paths, timezone, utc_now
```

