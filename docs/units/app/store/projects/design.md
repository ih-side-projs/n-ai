+++
format_version = 1
id = "nai.app.store.projects"
parent = "nai.app.store"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:c572526405ff551a5e07609e0c68737fb9d3649b69844231d43cc10a9718646e", doc = "sha256:238b0963e80f0b5fd23434492fa9a2a7c85026bbd75f95f5c319ffa2b706590e" }
+++

# Projects and nodes: design

`create_project` resolves `output_root` through `paths.resolve_output_root`, picks a slug unique among
the output root's directories and database rows, refuses dangerous roots, and prepares the directory with
a marker and manifest. An explicit `workspace_path` is the legacy path. `create_node` validates the kind
and lowercase-hyphenated name, assigns a sibling-unique slug, rejects dependencies that are not siblings
in the same project (`_validate_dependencies`), then recomputes hashes in the same transaction.

`_recompute_project_hashes` walks parents before children and dependencies recursively, raising
`DependencyCycleError` on a cycle. Each node's hash is `content_hash(spec_text, contract,
dependency_contract_hashes, parent_contract)`; only a dependency's contract (its interface) is hashed,
per the §4 amendment. When an old hash differs, the row is updated and `_mark_node_stale` moves
non-`draft`/`awaiting_approval` nodes to `stale` through `_apply_node_status_transition`. The recursion
itself lives in `_content_hashes`, which takes optional per-node `spec_text`/`contract` overrides and
writes nothing; `project_hash_preview` uses it to report what a re-ingest would change (the docs
change-impact report) without touching hashes, statuses or events.

That function is the single status gate: it checks `_ALLOWED_TRANSITIONS`, writes `node.status_changed`
(and `node.transition_rejected` for a bad edge, returning the message so the caller can commit), and on
`done` copies `content_hash` to `built_hash`. `transition_node_status` wraps it in a transaction and
raises `InvalidTransition` after the rejection event is committed. Requirements are replaced wholesale
with duplicate-id rejection; test records upsert on `(node_id, file_path)`.
