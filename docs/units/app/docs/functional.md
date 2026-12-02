+++
format_version = 1
id = "nai.app.docs"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Unit docs tooling"
code_paths = ["nai/docs/*.py", "nai/docs/templates/*.md"]
hashes = { code = "sha256:a35b99dc2b0cd8fc9e937d602368a464ddcda4a4be57edc7fd4cf7bd819f53b2", doc = "sha256:5c8d3811b0595445fbf233fe6d8d28768a71083363ec31be5aff0ecf9f394fcb" }
+++

# Unit docs tooling

Tooling for hierarchical per-unit docs: scaffold, check, sync, index, pack, show, stale and ack.

It loads a docs tree of `functional.md`, `design.md`, `interface.md` and optional `decisions.md` with TOML
frontmatter, validates structure, caps, links, code pointers, `uses` against imports and requirement IDs,
regenerates interface blocks, assembles per-unit context packs and writes `INDEX.md` atomically. The format
and loading rule are specified in `docs/design/unit-docs.md`.

## Requirements

None at this level; the tooling is specified by `docs/design/unit-docs.md`.
