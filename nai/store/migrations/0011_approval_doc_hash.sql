-- Unit docs are canonical (docs/design/unit-docs.md, section 5): an approval records which version of
-- which doc the owner reviewed. doc_hash is the normalised (whitespace-insensitive) hash of the doc body,
-- doc_text the approved body, so a later edit can be shown as a diff against what was approved.
ALTER TABLE approvals ADD COLUMN doc_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE approvals ADD COLUMN doc_text TEXT NOT NULL DEFAULT '';
