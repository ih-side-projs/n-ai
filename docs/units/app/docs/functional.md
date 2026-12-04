+++
format_version = 1
id = "nai.app.docs"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Unit docs tooling"
code_paths = ["nai/docs/*.py", "nai/docs/templates/*.md"]
hashes = { code = "sha256:ae3f64d0960cbf9ef2aa7ad8b1cadb1d70199e51662ece589e9ab6145c1a9c0f", doc = "sha256:a1e9dc7835bbb5e632a54d9b0ece3d09e333803f268f69be54ffb2d70f9266f5" }
+++

# Unit docs tooling

Tooling for hierarchical per-unit docs: scaffold, check, sync, index, pack, show, stale, ack and repo import.

It loads a docs tree of `functional.md`, `design.md`, `interface.md` and optional `decisions.md` with TOML
frontmatter, validates structure, caps, links, code pointers, `uses` against imports and requirement IDs,
regenerates interface blocks, assembles per-unit context packs, writes `INDEX.md` atomically, ingests
another repository's unit docs into the store (`nai project import`) without writing to that repository,
writes generated projects' unit docs from their store nodes (`emit`) and re-ingests docs edited outside
the runner (`ingest.sync_project`). The format
and loading rule are specified in `docs/design/unit-docs.md`.

## Requirements

None at this level; the tooling is specified by `docs/design/unit-docs.md`.
