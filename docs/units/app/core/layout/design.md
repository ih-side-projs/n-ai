+++
format_version = 1
id = "nai.app.core.layout"
parent = "nai.app.core"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:4a16588247c50eceaba0e4eabc41dde36f3b999463908c01b531e9fdf36a7ff7", doc = "sha256:85f0c14140ebe2f26b7022084a46c8ac2a21e360e79911e00535e12a4dc8f224" }
+++

# Project layout, paths and manifest: design

`layout.py` is pure (no filesystem I/O). Slugs are lowercase-hyphenated, never empty, and `unique_slug`
appends `-2`, `-3`; callers persist a slug and never recompute it on rename. `relative_parts` rejects
absolute paths, drive letters, NUL and `..`; `safe_join` is lexical only. `node_dir`/`spec_path` put the root
node at the project root and children under `specs/<node-path>`. The Python helpers express the flat
`src/<package>/` and `tests/` layout through the same functions.

`paths.py` validates output roots against `/`, the home directory and system directories. `resolve_output_root`
order is explicit > `NAI_OUTPUT_ROOT` > settings > `default_output_root` (sibling `outputs/` of a `.nai`
state directory). `prepare_project_dir` accepts an empty directory, or a non-empty one only with a matching
marker, and rejects a symlinked project path. `resolve_within` resolves symlinks before the containment
check. `write_atomic` writes a same-directory temp file, fsyncs and replaces; with `root` it also confines the
target's parent.

`manifest.py` reads `{"version": 1, "files": {...}}` or a bare map. `write` drops entries with unsafe paths
and sorts keys; `record` hashes the file or supplied content; `verify` reports missing, modified and unsafe
entries; `detect_hand_edits` records `project.hand_edit` and moves the owning node to `stale` unless `force`
accepts the new hashes; `scan` skips ignore directories and the marker/manifest themselves.
