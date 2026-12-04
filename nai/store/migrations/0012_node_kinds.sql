-- Unit-docs tree kinds (docs/design/unit-docs.md section 2.1): project -> application -> component, with
-- `integration` as a runtime-only kind. `system` becomes `project`; `subsystem` and `leaf` become
-- `component` (a leaf is derived: a component without child components). Same rebuild pattern as 0009.
PRAGMA FOREIGN_KEYS=OFF;

CREATE TABLE nodes_new (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    parent_id TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('project', 'application', 'component', 'integration')),
    name TEXT NOT NULL,
    objective TEXT NOT NULL DEFAULT '',
    spec_text TEXT NOT NULL DEFAULT '',
    contract_json TEXT NOT NULL DEFAULT '{}',
    settings_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'awaiting_approval', 'approved', 'ready', 'running',
                         'verifying', 'done', 'failed', 'escalated', 'blocked', 'stale')),
    content_hash TEXT,
    built_hash TEXT,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    test_command TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    slug TEXT,
    doc_id TEXT,
    doc_hashes_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE (id, project_id),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id, project_id) REFERENCES nodes(id, project_id) ON DELETE CASCADE
);

INSERT INTO nodes_new (
    id, project_id, parent_id, kind, name, objective, spec_text, contract_json,
    settings_json, status, content_hash, built_hash, attempts, test_command,
    created_at, updated_at, slug, doc_id, doc_hashes_json
)
SELECT id, project_id, parent_id,
       CASE kind WHEN 'system' THEN 'project' WHEN 'subsystem' THEN 'component' WHEN 'leaf' THEN 'component'
                 ELSE kind END,
       name, objective, spec_text, contract_json,
       settings_json, status, content_hash, built_hash, attempts, test_command,
       created_at, updated_at, slug, doc_id, doc_hashes_json
FROM nodes;

DROP TABLE nodes;
ALTER TABLE nodes_new RENAME TO nodes;

CREATE UNIQUE INDEX uq_nodes_one_root_per_project
    ON nodes(project_id) WHERE parent_id IS NULL;
CREATE UNIQUE INDEX uq_nodes_sibling_name
    ON nodes(project_id, parent_id, name) WHERE parent_id IS NOT NULL;
CREATE INDEX idx_nodes_project_status ON nodes(project_id, status);
CREATE INDEX idx_nodes_parent ON nodes(parent_id);
CREATE UNIQUE INDEX uq_nodes_sibling_slug
    ON nodes(project_id, parent_id, slug) WHERE parent_id IS NOT NULL AND slug IS NOT NULL;
CREATE INDEX idx_nodes_project_slug ON nodes(project_id, slug);
CREATE UNIQUE INDEX idx_nodes_doc_id ON nodes(project_id, doc_id) WHERE doc_id IS NOT NULL;

PRAGMA FOREIGN_KEYS=ON;
