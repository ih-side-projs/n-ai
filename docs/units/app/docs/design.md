+++
format_version = 1
id = "nai.app.docs"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:5db79bedfa4adbaab0a6469126a0b28a876dab94dbffc533b73c5fb864401f6d", doc = "sha256:14a78ac3688b2f3d2de0f2b8cc1a8e5d4d5a643a77c6ce41b7f494dd37d9147d" }
+++

# Unit docs tooling: design

As specified by `docs/design/unit-docs.md`; this records the code shape. `model.py` holds the constants,
`Doc`/`Unit`, prose caps and `DocsConfig.load`. `frontmatter.py` parses `+++` strictly and renders canonical
key order. `tree.py` walks the docs root without following symlinks, collects parse problems as `Finding`s,
checks ids, levels, directories and reachability, and builds the tree; `load_files` does the same from
in-memory markdown, so a commit needs no checkout.

`markdown.py` finds `nai-interface` blocks and parses caps, requirements, decisions, links, summaries and
hashes. `pointers.py` confines code pointers and resolves symbols through the language adapter.
`extract.py` regenerates blocks: `python-api`/`json-schema` read files, the other kinds import only `nai`
callables, contracts are authored.

`check.py` produces all findings; `ops.py` syncs blocks, guards `ack` and scaffolds; `pack.py` applies the
loading rule (escaped `NAI-DATA` delimiters, narrowed neighbours); `index.py` renders `INDEX.md`; `cli.py`
dispatches.

`ingest.py` imports a repository: preflight (local path, clean tree, read-only `check`), nodes matched by
frontmatter id (`nodes.doc_id`), unchanged units skipped by normalised hash; the project starts paused and
the source repo is never written. `gitsafe.py` refuses repository config that names programs, runs git
through `nai.exec` with hooks and fsmonitor disabled, and reads a commit's markdown with `docs_at`
(`ls-tree`/`show`).

`emit.py` writes generated projects' docs under `specs/` (spec text is the functional body, contract a
`contract` block; integration nodes get none), and a single-app root also backs `specs/app/`.
`ingest.sync_project` feeds docs whose hash changed back through the store's writers.

`impact.py` compares each unit's doc hashes with `nodes.doc_hashes_json` and builds the section 10 report:
changed units; the units STO-5 would stale (`Store.project_hash_preview`: the same recursion with the
re-ingest's spec and contract, writing nothing); callers named by `uses`; change-rule violations; one task
per unit with its requirements and pack size. Only `--request` calls a model: `docs_impact_request` (X10)
gets `INDEX.md` and the request in `NAI-DATA` blocks and answers through `call_structured_json` (X1) with
unit ids, a proposal only.
