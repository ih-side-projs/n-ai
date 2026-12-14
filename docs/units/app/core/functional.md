+++
format_version = 1
id = "nai.app.core"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Core library"
code_paths = []
hashes = { code = "", doc = "sha256:b83fa37a98b59e3d9cdc006a1452ad322ac44c1614614dadcf4ce86dd4e2cdd2" }
+++

# Core library

The core library holds what every pipeline shares: model client, workspace, agents and the CLI.

It is the refactored v1 program plus extensions: the model client and structured output, the confined
workspace with its command runner and verification gate, project layout and manifest, the coder and
consult agents (also used by build jobs), the command line with `nai doctor`, and terminal output.
