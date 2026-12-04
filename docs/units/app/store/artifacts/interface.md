+++
format_version = 1
id = "nai.app.store.artifacts"
parent = "nai.app.store"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.store.base"]
interface_source = "code"
hashes = { code = "sha256:a5967ca3e2a6c286bde6785f57eb6fe9c42d821740ed11df44c7c5a0f6943dbe", doc = "sha256:d79dce2f58122d93f77bc78431f432767943f056c8e400790d9a47342534b833" }
+++

# Artifacts, approvals and registries: interface

Exposes `add_artifact`/`list_artifacts`, `add_approval`/`list_approvals`,
`save_model_profile`/`get_model_profile` and `register_tool_def`/`list_tool_defs`. Uses
`nai.app.store.base` for transactions, events and constants.

Callers pass bytes or text and a node/project id; artifact bytes flow to the workspace and a row flows
back as an id. Approval rows flow toward the runner and dashboard; profiles and tool definitions are read
by the runner's model client and the tool registry.

```nai-interface kind="python-api"
# nai/store/artifacts.py
class ArtifactsMixin(StoreBase):
    # Artifacts, approvals, model profiles and tool definitions.
    def add_artifact(self, project_id: str, kind: str, content: str | bytes, *, node_id: str | None=None, filename: str='artifact.txt') -> str: ...
    def list_artifacts(self, project_id: str, *, node_id: str | None=None) -> list[dict[str, Any]]: ...
    def add_approval(self, node_id: str, stage: str, decision: str, *, note: str='', approval_id: str | None=None, doc_hash: str='', doc_text: str='') -> str: ...
        # Record an approval. ``doc_hash``/``doc_text`` identify the unit-doc version that was reviewed.
    def list_approvals(self, node_id: str) -> list[dict[str, Any]]: ...
    def save_model_profile(self, name: str, reasoner: dict[str, Any], coder: dict[str, Any], *, swap_cost_seconds: float | None=None) -> None: ...
    def get_model_profile(self, name: str) -> dict[str, Any] | None: ...
    def register_tool_def(self, name: str, description: str, parameters: dict[str, Any], family: str, side_effects: str, timeout_seconds: int) -> None: ...
    def list_tool_defs(self, *, family: str | None=None) -> list[dict[str, Any]]: ...

# re-exports: APPROVAL_STAGES, ARTIFACT_KINDS, Any, Path, StoreBase, StoreError, TYPE_CHECKING, new_id, utc_now
```

Tables owned (schema after all migrations):

```nai-interface kind="sql-schema" target="nai.store:Store#artifacts,approvals,model_profiles,tool_defs"
CREATE TABLE approvals ( id TEXT PRIMARY KEY, node_id TEXT NOT NULL, stage TEXT NOT NULL CHECK (stage IN ('component-map', 'interfaces', 'component-spec', 'escalation')), decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected', 'edited')), note TEXT NOT NULL DEFAULT '', time TEXT NOT NULL, doc_hash TEXT NOT NULL DEFAULT '', doc_text TEXT NOT NULL DEFAULT '', FOREIGN KEY (node_id) REFERENCES nodes(id) ON DELETE CASCADE );
CREATE TABLE artifacts ( id TEXT PRIMARY KEY, project_id TEXT NOT NULL, node_id TEXT, kind TEXT NOT NULL CHECK (kind IN ('spec', 'contract', 'code', 'test', 'output-file', 'report', 'log')), path TEXT NOT NULL, sha1 TEXT NOT NULL, created_at TEXT NOT NULL, FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE, FOREIGN KEY (node_id, project_id) REFERENCES nodes(id, project_id) ON DELETE RESTRICT );
CREATE TABLE model_profiles ( name TEXT PRIMARY KEY, reasoner_json TEXT NOT NULL, coder_json TEXT NOT NULL, swap_cost_seconds REAL CHECK (swap_cost_seconds IS NULL OR swap_cost_seconds >= 0) );
CREATE TABLE tool_defs ( name TEXT PRIMARY KEY, description TEXT NOT NULL, parameters_json TEXT NOT NULL, family TEXT NOT NULL, side_effects TEXT NOT NULL CHECK (side_effects IN ('none', 'writes-outputs')), timeout_seconds INTEGER NOT NULL CHECK (timeout_seconds > 0) , input_schema_json TEXT);
CREATE INDEX idx_approvals_node ON approvals(node_id);
CREATE INDEX idx_artifacts_node ON artifacts(node_id);
CREATE INDEX idx_artifacts_project ON artifacts(project_id);
```
