+++
format_version = 1
id = "nai.app.store.backup"
parent = "nai.app.store"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.layout", "nai.app.store.base"]
interface_source = "code"
hashes = { code = "sha256:3eb1e549dd60c797329331b60c4d725ec7b737abb8a06f20b20444126028065e", doc = "sha256:5931169ecb7ecf7f00770a36c11f02149d8d2c66922151dd0799dd674373128d" }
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

# re-exports: Any, ExportImportError, LEGACY_NODE_KINDS, Path, StoreBase, StoreError, TYPE_CHECKING, canonical_json, datetime, layout, manifest, new_id, paths, timezone, utc_now
```

