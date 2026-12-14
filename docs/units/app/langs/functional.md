+++
format_version = 1
id = "nai.app.langs"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Language adapters"
code_paths = ["nai/langs/__init__.py"]
hashes = { code = "sha256:fecd1b903b8c5b81c615688c2d0533e6f1362eb428c0d3af3e9b0903117f0b76", doc = "sha256:a845b3d0ddc378fb632254c297c7ad731ebceee4bf9f4fa6d1bf24a5beafb1ae" }
+++

# Language adapters

Registry of language adapters that supply layout, stubs, commands and result parsing per application.

Importing the package registers the built-in Python, Swift, TypeScript, Go, Rust, C and C++ adapters. The registry is the only list of supported languages; the build pipeline asks the adapter for every language-specific decision and never hard-codes one. The data are project and node records plus frozen contracts; the adapter returns paths, stub files, commands and normalized parse results.

## Requirements

None at this level; each adapter sub-unit states its language's behaviour.
