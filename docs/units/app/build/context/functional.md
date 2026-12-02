+++
format_version = 1
id = "nai.app.build.context"
parent = "nai.app.build"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Context packs, stubs and structured output"
code_paths = ["nai/build/context_pack.py", "nai/build/stubs.py", "nai/build/structured.py", "nai/build/tools_bridge.py"]
hashes = { code = "sha256:fe61af69fcddd1bd396f86da8951161e24e15305185d069617e5becb7e10840f", doc = "sha256:6686be371850221aee396f04f14788990a599b1f95f37a4f096fe1f3839d0bf9" }
+++

# Context packs, stubs and structured output

Builds each job's context pack, contract stubs, structured-output schemas and allowlisted tool bundle.

A context pack is deterministic text with fixed sections: environment block, API notes, component spec, language knowledge, shared entities, dependency interfaces, style guide and allowed tools. Contract stubs are Python source files generated from the frozen parent contract. `structured` re-exports the shared structured-JSON helper and the author-tests, diagnose and review schemas. `tools_bridge` selects tools for a node, renders them for the model, and wraps their execution.

## Requirements

- **BLD-1** Each build job's pack includes only signatures and docstrings of dependency code, the shared entities it touches, the environment block, language knowledge and the allowed tools; the pack is stored as an artifact and must fit `coder_ctx_limit * context_pack_max_fraction` (default 0.5) or the node needs decomposition.
- **BLD-2** `contract_stub` generates source files with the frozen contract's signatures, types and docstrings whose bodies raise `NotImplementedError`, then checks they import (and type-check where the adapter supports it).
