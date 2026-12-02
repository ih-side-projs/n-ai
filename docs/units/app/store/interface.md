+++
format_version = 1
id = "nai.app.store"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.layout", "nai.app.langs.base"]
interface_source = "code"
hashes = { code = "sha256:b082573e7e9a8f436921eefe3390b4ada51c5e78386e2e816a619d024c271d0e", doc = "sha256:9a69fc24c2b4d8e1fc307dd5200a6b2ed7bc37e20dd2f81a2a7ec56fd89e5314" }
+++

# Store: interface

Exposes `Store(db_path, *, read_only=False, backup_dir=None, backup_keep=7, migration_dir=None,
allow_thread_sharing=False)`, its context-manager and `close()`, and the re-exported error classes,
`canonical_json`, `content_hash`, `sha1_text`, `new_id` and `utc_now`. The mixins add the method groups
described in the sub-units.

Uses `nai.app.core.layout` (`layout`, `paths`, `manifest`) to place project trees and `nai.app.langs.base`
to validate `settings.language`. Data flows inward: callers pass a database path and row values or ids;
the store returns decoded dicts and writes files under the project workspace. A read-only store accepts
only queries except `enqueue_command`, which appends to `commands`; the runner reads that inbox.

```nai-interface kind="python-api" target="nai/store/__init__.py,nai/store/store.py"
# nai/store/__init__.py
# re-exports: DependencyCycleError, DependencyError, ExportImportError, InvalidTransition, Store, StoreError, canonical_json, content_hash, new_id, sha1_text, utc_now

# nai/store/store.py
class Store(ProjectsMixin, JobsMixin, ArtifactsMixin, WorkersMixin, BackupMixin):
    # SQLite store with migrations, status transitions, hashes and project bundles.
    ...

# re-exports: APPROVAL_STAGES, ARTIFACT_KINDS, Any, ArtifactsMixin, BackupMixin, COMMAND_ACTIONS, DependencyCycleError, DependencyError, ExportImportError, HASH_DESIGN_STATUSES, InvalidTransition, Iterator, JOB_KINDS, JobsMixin, NODE_KINDS, NODE_STATUSES, PROJECT_STATUSES, Path, ProjectsMixin, PurePosixPath, Sequence, StoreBase, StoreError, WorkersMixin, canonical_json, content_hash, datetime, language_registry, language_support, layout, manifest, new_id, paths, sha1_text, timedelta, timezone, utc_now
```
