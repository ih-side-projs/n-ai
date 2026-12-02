+++
format_version = 1
id = "nai.app.docs"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:a35b99dc2b0cd8fc9e937d602368a464ddcda4a4be57edc7fd4cf7bd819f53b2", doc = "sha256:9cba4ddbce755d64481278632d89661aeca6c479904477d179c6b883217dd8a3" }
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
text in escaped `NAI-DATA` delimiters. `index.py` renders `INDEX.md`, and `cli.py` dispatches the actions.
