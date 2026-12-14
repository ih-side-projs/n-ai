+++
format_version = 1
id = "nai"
parent = ""
level = "project"
doc = "functional"
status = "unreviewed"
title = "N-AI"
code_paths = []
hashes = { code = "", doc = "sha256:34c807efd0a2b3e2157aaa5100167a25f47ce91b544967fa1ffb63d7b4f2799d" }
+++

# N-AI

N-AI turns a rough project brief into a tested codebase using only locally served models.

The owner describes a project; N-AI refines it through questions, decomposes it into a tree of specs
with frozen interface contracts, gets the owner's approval at defined gates, then builds each unit as
stubs, frozen tests and code, and integrates upward. Every job, event, artifact and model call is stored,
so runs can be resumed and audited. Users: one owner on one machine, with optional build workers on the LAN.

Core workflows: create a project (brief, or an imported spec) and answer intake questions; review and
approve specs and contracts; watch builds and logs on the dashboard; handle escalations; run benchmarks.

Non-goals: multi-user hosting, cloud deployment, Windows-native support, model training, running two
projects' GPU jobs at the same instant, and automatic use of external AI services.

## Requirements
- **G1** Build programs larger than one model context by decomposing specs recursively into units a small local coder model can implement.
- **G2** No project content leaves the machine: the only runtime calls go to the configured model server and to workers the owner configures.
- **G3** Resumable, inspectable and incremental: every decision, job and result is stored; a spec change rebuilds only what depends on it.
- **G4** Python owns control flow, checks and context assembly; models only do narrow generation and judgment jobs.
- **G5** One tool registry serves both the pipeline and an MCP server.
- **G6** A local web dashboard tracks projects, approvals, live logs, tools and models.
- **G7** N-AI measures itself: benchmarks and metrics set safe unit sizes and catch regressions.
