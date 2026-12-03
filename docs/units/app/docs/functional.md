+++
format_version = 1
id = "nai.app.docs"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Unit docs tooling"
code_paths = ["nai/docs/*.py", "nai/docs/templates/*.md"]
hashes = { code = "sha256:394c769fad504a0c8d7113926ef3346a01784194a423a347275958b1247c4514", doc = "sha256:0ba77c4fffe7c5c02d187612b31bff7a22c905c3532339707619d84a1e0d4741" }
+++

# Unit docs tooling

Tooling for hierarchical per-unit docs: scaffold, check, sync, index, pack, show, stale, ack and repo import.

It loads a docs tree of `functional.md`, `design.md`, `interface.md` and optional `decisions.md` with TOML
frontmatter, validates structure, caps, links, code pointers, `uses` against imports and requirement IDs,
regenerates interface blocks, assembles per-unit context packs, writes `INDEX.md` atomically, and ingests
another repository's unit docs into the store (`nai project import`) without writing to that repository. The format
and loading rule are specified in `docs/design/unit-docs.md`.

## Requirements

None at this level; the tooling is specified by `docs/design/unit-docs.md`.
