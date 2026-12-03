+++
format_version = 1
id = "nai.app.store.base"
parent = "nai.app.store"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.layout", "nai.app.langs.base", "nai.app.store.backup"]
interface_source = "code"
hashes = { code = "sha256:4d8d3c9ff3f331a34fc6fb23bded11b7de96ec38ae8039e7566e49df9947e3e1", doc = "sha256:5cb35777796ca1dcc45c316528c0c6d8577a9fdbfe90e2ce1e687b1ce6530fca" }
+++

# Store core: connection, migrations, events: interface

Exposes `StoreBase` (connection, `close`, `schema_version`, `record_event`), the status/kind/action
constants, JSON-column and timestamp helpers, `_transaction`, and the hashing and error APIs
(`canonical_json`, `content_hash`, `sha1_text`, `StoreError` and subclasses). Uses `nai.app.core.layout`
and `nai.app.langs.base`.

Callers construct it with a database path; it returns decoded rows and event ids. It owns the
`schema_migrations` table below; each sub-unit's interface carries the schema of the tables it owns.

```nai-interface kind="python-api"
# nai/store/_base.py
class StoreBase:
    def __init__(self, db_path: str | Path, *, read_only: bool=False, backup_dir: str | Path | None=None, backup_keep: int=7, migration_dir: str | Path | None=None, allow_thread_sharing: bool=False) -> None: ...
    def close(self) -> None: ...
    @property
    def schema_version(self) -> int: ...
    def record_event(self, project_id: str, event_type: str, message: str, *, node_id: str | None=None, job_id: str | None=None, level: str='info', data: dict[str, Any] | None=None) -> str: ...

# re-exports: Any, Iterator, Path, StoreError, TYPE_CHECKING, layout, manifest, new_id, paths, utc_now

# nai/store/_common.py
def utc_now() -> str: ...
    # UTC ISO-8601 timestamp with a Z suffix.

def new_id() -> str: ...
    # Short globally-unique identifier suitable for SQLite primary keys.

# re-exports: Any, ExportImportError, Path, PurePosixPath, StoreError, TYPE_CHECKING, canonical_json, datetime, language_registry, language_support, layout, manifest, paths, timedelta, timezone

# nai/store/hashing.py
def canonical_json(value: Any) -> str: ...
    # Serialize JSON deterministically, rejecting values JSON cannot represent.

def sha1_text(value: str | bytes) -> str: ...

def content_hash(spec_text: str, contract: Any, dependency_hashes: Iterable[str]=(), parent_contract: Any | None=None) -> str: ...
    # Return the STO-5 hash for one node.

# re-exports: Any, Iterable

# nai/store/errors.py
class StoreError(Exception):
    # Base class for store errors.
    ...

class InvalidTransition(StoreError):
    # Raised when a node status transition is not permitted by STO-4.
    ...

class DependencyError(StoreError):
    # Raised when a node dependency is not a sibling in the same project.
    ...

class DependencyCycleError(DependencyError):
    # Raised when a dependency cycle is found while hashing a project tree.
    ...

class ExportImportError(StoreError):
    # Raised for malformed or unsafe project export bundles.
    ...
```


```nai-interface kind="sql-schema" target="nai.store:Store#schema_migrations"
CREATE TABLE schema_migrations ( version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL );
```
