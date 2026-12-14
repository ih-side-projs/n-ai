+++
format_version = 1
id = "nai.app.docs"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Unit docs tooling"
code_paths = ["nai/docs/*.py", "nai/docs/templates/*.md"]
hashes = { code = "sha256:5db79bedfa4adbaab0a6469126a0b28a876dab94dbffc533b73c5fb864401f6d", doc = "sha256:2baa83ec04995e8afe1e0f94b62c891f9ef439805f0d154482aec93d342c78f7" }
+++

# Unit docs tooling

Tooling for hierarchical per-unit docs: scaffold, check, sync, index, pack, stale, ack, import and
impact reports.

It loads a docs tree of `functional.md`, `design.md`, `interface.md` and optional `decisions.md` with TOML
frontmatter, validates structure, caps, links, code pointers, `uses` against imports and requirement IDs,
regenerates interface blocks, assembles per-unit context packs, writes `INDEX.md` atomically, ingests
another repository's unit docs into the store (`nai project import`) without writing to that repository,
writes generated projects' unit docs from their store nodes (`emit`), re-ingests docs edited outside the
runner (`ingest.sync_project`) and reports the impact of changed docs (`impact`). The format
and loading rule are specified in `docs/design/unit-docs.md`.

## Requirements

None at this level; the tooling is specified by `docs/design/unit-docs.md`.
