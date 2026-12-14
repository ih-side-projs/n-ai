+++
format_version = 1
id = "nai.app.core.layout"
parent = "nai.app.core"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Project layout, paths and manifest"
code_paths = ["nai/layout.py", "nai/paths.py", "nai/manifest.py"]
hashes = { code = "sha256:4a16588247c50eceaba0e4eabc41dde36f3b999463908c01b531e9fdf36a7ff7", doc = "sha256:f6ec2d14b7ee048dbc3852c4eb0dd875e3927369eac0e288b8dc2327b69e6711" }
+++

# Project layout, paths and manifest

Deterministic project paths, filesystem guards, the project marker and the sha256 file manifest.

`layout` is pure: it computes project, spec, source and test locations, including Python's flat package
layout. `paths` validates output roots, refuses dangerous locations, confines resolved paths to the project,
writes markers and files atomically. `manifest` records each written file's hash and reports hand edits.

## Requirements

None at this level; the layout helpers implement no requirement ID of their own.
