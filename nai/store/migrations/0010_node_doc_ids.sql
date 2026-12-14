-- Unit docs (docs/design/unit-docs.md): nodes ingested from unit docs are matched by the stable `id` in
-- their frontmatter, so importing the same docs again updates nodes instead of duplicating them.
-- doc_hashes_json holds each doc's normalised hash at the last ingest ({"functional": "sha256:..", ...}).
ALTER TABLE nodes ADD COLUMN doc_id TEXT;
ALTER TABLE nodes ADD COLUMN doc_hashes_json TEXT NOT NULL DEFAULT '{}';
CREATE UNIQUE INDEX IF NOT EXISTS idx_nodes_doc_id ON nodes(project_id, doc_id) WHERE doc_id IS NOT NULL;
