+++
format_version = 1
id = "nai.app.store.projects"
parent = "nai.app.store"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.layout", "nai.app.docs", "nai.app.store.base"]
interface_source = "code"
hashes = { code = "sha256:c572526405ff551a5e07609e0c68737fb9d3649b69844231d43cc10a9718646e", doc = "sha256:ba843454ad058debfa012b8a538dfeab001438ce295317a0b1d9fc6892caccd7" }
+++

# Projects and nodes: interface

Exposes project CRUD and resolution (`create_project`, `find_project`, `relocate_project`), node CRUD
(`create_node`, `get_node`, `list_nodes`), spec/contract/settings/dependency writers,
`recompute_project_hashes`, `transition_node_status`, requirement/test-record storage, and the unit-docs
link (`set_node_doc`, `node_by_doc_id`: frontmatter id plus per-doc hashes, migration 0010), and
`list_all_nodes` (every depth; `list_nodes` without a parent returns roots only). Uses
`nai.app.core.layout` and `nai.app.store.base`.

Callers pass ids and row values; the store returns decoded dicts (`get_node` adds `depends_on`, `path`
and `settings`); every spec, contract, settings or dependency write regenerates the node's unit docs
under `specs/` (`refresh_unit_docs`, `nai.docs.emit`; not for imported projects), laid out per
`project_single_app` (no `application` node: the root also backs `specs/app/`). Kinds are `project`,
`application`, `component`, `integration` (migration 0012). Hash and status changes flow
back to callers as exceptions and events.

```nai-interface kind="python-api"
# nai/store/projects.py
class ProjectsMixin(StoreBase):
    # Project and node lifecycle, dependencies, hashing and status transitions.
    def create_project(self, name: str, brief: str='', workspace_path: str | Path | None=None, *, settings: dict[str, Any] | None=None, project_id: str | None=None, output_root: str | Path | None=None) -> str: ...
    def get_project(self, project_id: str) -> dict[str, Any] | None: ...
    def list_projects(self, *, status: str | None=None) -> list[dict[str, Any]]: ...
    def update_project(self, project_id: str, *, name: str | None=None, brief: str | None=None, workspace_path: str | Path | None=None, status: str | None=None, settings: dict[str, Any] | None=None) -> None: ...
    def set_project_status(self, project_id: str, status: str) -> None: ...
        # Single validated entry point for owner/runtime project lifecycle changes.
    def update_project_status(self, project_id: str, status: str) -> None: ...
        # BLD-12 alias used by the build pipeline after root integration passes.
    def find_project(self, query: str) -> dict[str, Any] | None: ...
        # Resolve a project by id, slug or name (id wins, then slug, then name).
    def update_node_name(self, node_id: str, name: str) -> None: ...
        # Rename a node without changing its slug or moving any files.
    def relocate_project(self, project_id: str, new_output_root: str | Path, *, force: bool=False) -> Path: ...
        # Move a project tree to ``<new_output_root>/<slug>`` after manifest verification.
    def create_node(self, project_id: str, name: str, kind: str, *, parent_id: str | None=None, objective: str='', spec_text: str='', contract: dict[str, Any] | None=None, depends_on: Sequence[str]=(), test_command: str | None=None, node_id: str | None=None, settings: dict[str, Any] | None=None) -> str: ...
    def get_node(self, node_id: str) -> dict[str, Any] | None: ...
    def list_all_nodes(self, project_id: str) -> list[dict[str, Any]]: ...
        # Every node of a project, at any depth (``list_nodes`` without a parent returns only roots).
    def list_nodes(self, project_id: str, *, parent_id: str | None=None) -> list[dict[str, Any]]: ...
    def refresh_unit_docs(self, node_id: str) -> dict[str, str]: ...
        # Write the node's unit docs under ``<project root>/specs/`` and record their hashes (docs canonical).
    def project_single_app(self, project_id: str) -> bool: ...
        # True while a project has no `application` node: its root's spec is then the application's.
    def set_node_doc(self, node_id: str, doc_id: str, doc_hashes: dict[str, str]) -> None: ...
        # Link a node to its unit docs: the frontmatter id and each doc's normalised hash at ingest.
    def node_by_doc_id(self, project_id: str, doc_id: str) -> dict[str, Any] | None: ...
        # The node ingested from the unit docs with this frontmatter id, if any.
    def update_node_spec(self, node_id: str, spec_text: str) -> None: ...
    def update_node_contract(self, node_id: str, contract: dict[str, Any]) -> None: ...
    def update_node_settings(self, node_id: str, settings: dict[str, Any]) -> None: ...
        # Replace a node's per-node settings (application language/platform).
    def set_node_dependencies(self, node_id: str, depends_on: Sequence[str]) -> None: ...
    def set_node_test_command(self, node_id: str, test_command: str | None) -> None: ...
        # Set the node's verification command (the command is not part of STO-5's hash).
    def increment_node_attempts(self, node_id: str, amount: int=1) -> int: ...
        # Increment the persisted node attempt counter and return its new value.
    def recompute_project_hashes(self, project_id: str) -> dict[str, str]: ...
    def project_hash_preview(self, project_id: str, overrides: dict[str, dict[str, Any]]) -> dict[str, dict[str, str]]: ...
        # What ``recompute_project_hashes`` would change if *overrides* were written, writing nothing.
    def transition_node_status(self, node_id: str, new_status: str, *, note: str='', data: dict[str, Any] | None=None) -> str: ...
        # Apply the authoritative node-status transition function.
    def replace_requirements(self, node_id: str, requirements: Sequence[dict[str, Any]]) -> None: ...
    def list_requirements(self, node_id: str) -> list[dict[str, Any]]: ...
    def upsert_test_record(self, node_id: str, file_path: str, requirement_ids: Sequence[str], frozen_hash: str, *, last_result: str='none', last_run_at: str | None=None) -> None: ...
    def list_test_records(self, node_id: str) -> list[dict[str, Any]]: ...

# re-exports: Any, DependencyCycleError, DependencyError, HASH_DESIGN_STATUSES, InvalidTransition, NODE_KINDS, NODE_STATUSES, PROJECT_STATUSES, Path, Sequence, StoreBase, StoreError, canonical_json, content_hash, layout, manifest, new_id, paths, sha1_text, utc_now
```

Tables owned (schema after all migrations):

```nai-interface kind="sql-schema" target="nai.store:Store#projects,nodes,node_dependencies,requirements,test_records"
CREATE TABLE node_dependencies ( node_id TEXT NOT NULL, dependency_node_id TEXT NOT NULL, ordinal INTEGER NOT NULL CHECK (ordinal >= 0), PRIMARY KEY (node_id, dependency_node_id), UNIQUE (node_id, ordinal), CHECK (node_id <> dependency_node_id), FOREIGN KEY (node_id) REFERENCES nodes(id) ON DELETE CASCADE, FOREIGN KEY (dependency_node_id) REFERENCES nodes(id) ON DELETE CASCADE );
CREATE TABLE "nodes" ( id TEXT PRIMARY KEY, project_id TEXT NOT NULL, parent_id TEXT, kind TEXT NOT NULL CHECK (kind IN ('project', 'application', 'component', 'integration')), name TEXT NOT NULL, objective TEXT NOT NULL DEFAULT '', spec_text TEXT NOT NULL DEFAULT '', contract_json TEXT NOT NULL DEFAULT '{}', settings_json TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'awaiting_approval', 'approved', 'ready', 'running', 'verifying', 'done', 'failed', 'escalated', 'blocked', 'stale')), content_hash TEXT, built_hash TEXT, attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0), test_command TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, slug TEXT, doc_id TEXT, doc_hashes_json TEXT NOT NULL DEFAULT '{}', UNIQUE (id, project_id), FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE, FOREIGN KEY (parent_id, project_id) REFERENCES nodes(id, project_id) ON DELETE CASCADE );
CREATE TABLE "projects" ( id TEXT PRIMARY KEY, name TEXT NOT NULL, brief TEXT NOT NULL DEFAULT '', workspace_path TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'done', 'cancelled', 'archived')), created_at TEXT NOT NULL, settings_json TEXT NOT NULL DEFAULT '{}' , slug TEXT, output_root TEXT);
CREATE TABLE requirements ( node_id TEXT NOT NULL, requirement_id TEXT NOT NULL, text TEXT NOT NULL, testable INTEGER NOT NULL CHECK (testable IN (0, 1)), PRIMARY KEY (node_id, requirement_id), FOREIGN KEY (node_id) REFERENCES nodes(id) ON DELETE CASCADE );
CREATE TABLE test_records ( node_id TEXT NOT NULL, file_path TEXT NOT NULL, requirement_ids_json TEXT NOT NULL DEFAULT '[]', frozen_hash TEXT NOT NULL, last_result TEXT NOT NULL DEFAULT 'none' CHECK (last_result IN ('pass', 'fail', 'error', 'none')), last_run_at TEXT, PRIMARY KEY (node_id, file_path), FOREIGN KEY (node_id) REFERENCES nodes(id) ON DELETE CASCADE );
CREATE INDEX idx_node_dependencies_dependency ON node_dependencies(dependency_node_id);
CREATE UNIQUE INDEX idx_nodes_doc_id ON nodes(project_id, doc_id) WHERE doc_id IS NOT NULL;
CREATE INDEX idx_nodes_parent ON nodes(parent_id);
CREATE INDEX idx_nodes_project_slug ON nodes(project_id, slug);
CREATE INDEX idx_nodes_project_status ON nodes(project_id, status);
CREATE INDEX idx_requirements_node ON requirements(node_id);
CREATE INDEX idx_test_records_node ON test_records(node_id);
CREATE UNIQUE INDEX uq_nodes_one_root_per_project ON nodes(project_id) WHERE parent_id IS NULL;
CREATE UNIQUE INDEX uq_nodes_sibling_name ON nodes(project_id, parent_id, name) WHERE parent_id IS NOT NULL;
CREATE UNIQUE INDEX uq_nodes_sibling_slug ON nodes(project_id, parent_id, slug) WHERE parent_id IS NOT NULL AND slug IS NOT NULL;
CREATE UNIQUE INDEX uq_projects_output_slug ON projects(output_root, slug) WHERE slug IS NOT NULL;
```
