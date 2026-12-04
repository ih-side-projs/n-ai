+++
format_version = 1
id = "nai.app.docs"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:ae3f64d0960cbf9ef2aa7ad8b1cadb1d70199e51662ece589e9ab6145c1a9c0f", doc = "sha256:adcd2af4cf1bd1a2c2a83f331d36e5b72f7f49d9b863eed5b4f217e7f8004523" }
+++

# Unit docs tooling: design

Implemented as specified by `docs/design/unit-docs.md`; this doc records the code shape. `model.py` holds
the constants, `Doc`/`Unit` dataclasses, prose caps and `DocsConfig.load`, which validates `nai-docs.toml`
and turns requirement prefixes into a regex. `frontmatter.py` parses the `+++` block strictly (unknown
keys, byte and list limits) and renders it in canonical key order. `tree.py` walks the docs root without
following symlinks, parses each doc into `Finding`s rather than raising, checks ids, levels, parent
directories and reachability, and builds the unit tree.

`markdown.py` validates and finds `nai-interface` blocks, computes prose and caps, parses requirements and
decisions, finds links and derives the first-sentence summary and normalised hash. `pointers.py` parses and
confines code pointers (no absolute paths, `..` or symlink escapes), resolves symbols through the language
adapter and hashes the named code. `extract.py` regenerates blocks: `python-api`/`json-schema` only read
files, while `cli`, `http-routes`, `job-kinds` and `sql-schema` import only callables inside the installed
`nai` package; contract blocks are authored.

`check.py` produces all findings; `ops.py` syncs blocks back to front (offsets stay valid), refuses `ack`
while blocks are stale, and scaffolds units atomically. `pack.py` applies the loading rule and wraps repo
text in escaped `NAI-DATA` delimiters and narrows used units' interfaces to what the unit imports.
`index.py` renders `INDEX.md`, and `cli.py` dispatches the actions.

`ingest.py` imports a repository: preflight (local path, clean tree), `check` with read-only extractors only,
then nodes matched by frontmatter id (`nodes.doc_id`), unchanged units skipped by normalised hash; the
project starts paused and gets its own directory, so the source repo is never written. `gitsafe.py` refuses
repository config that names programs (fsmonitor, filters, includes, aliases, ...) and runs git through
`nai.exec` with hooks and fsmonitor disabled; the import branch is created without a checkout.

`emit.py` writes generated projects' docs under `specs/` (spec text as the functional body, contract as
a `contract` block; integration nodes get none), keeping status frontmatter. `ingest.sync_project` feeds
docs whose normalised hash changed back through the store's writers.
