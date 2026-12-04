+++
format_version = 1
id = "nai.app.core.agents"
parent = "nai.app.core"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Coder, consult and v1 orchestrator agents"
code_paths = ["nai/coder.py", "nai/consult.py", "nai/orchestrator.py", "nai/session.py", "nai/toolspec.py"]
hashes = { code = "sha256:a9d9a072620b5fb1bfabddf786479377b55926ac4471990191820f4beb482d5f", doc = "sha256:9753423d67c8492264bb2a405c844bfbb21390eec2776a83577b9f040a2c1e4c" }
+++

# Coder, consult and v1 orchestrator agents

The v1 coder, consult and orchestrator agents, their session state and tool schemas.

`Coder` runs a bounded tool loop over `Workspace` tools (plus optional allowlisted tools); `ConsultThreads`
keeps named reasoner conversations; `Orchestrator` drives the lead loop that delegates, consults, writes a
plan and finishes. `session` supplies the initial spec message, atomic state save/load and context
compaction, and `toolspec` defines the OpenAI tool schemas. Build jobs reuse `Coder` and `ConsultThreads`.

## Requirements

- **CORE-8** The six v1 scenarios (S1-S6) pass through `python -m nai` as the regression baseline for the orchestrator, coder, consult and session behaviour.
