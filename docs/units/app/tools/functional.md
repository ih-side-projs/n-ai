+++
format_version = 1
id = "nai.app.tools"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Tool registry and MCP server"
code_paths = ["nai/tools/**/*.py"]
hashes = { code = "sha256:e30f262dc0579f0c727de3bcbebb94153d9e0d678cb5c42f55c5984352636828", doc = "sha256:2fb2b01bd7dd1dd71ef90653ad44fe95a59652eb9e373a09cd5b27e40c8f0f4b" }
+++

# Tool registry and MCP server

One tool registry that emits OpenAI and MCP schemas, a sandboxed executor, and the stdio MCP server.

Tools are type-hinted functions registered with a decorator recording name, family, side effects and timeout. The registry derives JSON schemas, filters by allowlist and calls tools in a per-call sandbox. Two meta-tools support discovery. The MCP server exposes `initialize`, `tools/list` and `tools/call`; `nai mcp` runs it over stdio.

## Requirements

- **TLS-1** Tools are type-hinted functions registered by decorator; the registry derives a JSON schema and emits both OpenAI and MCP definitions.
- **TLS-2** `nai mcp` serves the registry over stdio with MCP `initialize`, `tools/list` and `tools/call`; `--http` is unimplemented.
- **TLS-3** An allowlist limits which schemas are offered, and `call_tool` refuses any tool outside it.
- **TLS-4** The `meta` family provides `list_tools(family)` and `describe_tool(name)`; family skill text is added when a provider exposes `get_family_skill`.
- **TLS-5** Each call runs in a sandbox rooted at the workspace: writes only under `outputs/` or policy directories, escapes return `ERROR:`, with a timeout and 1 MiB output cap.
- **TLS-6** The shipped stdlib families are `data_files` (CSV/JSON read and write, diff, zip/unzip) and `project_introspection` (nodes, contract stub, requirements).
- **TLS-7** Every tool returns a human-readable string; file-creating tools return the relative path and byte size, and errors start with `ERROR:`.
- **TLS-8** Adding a tool is one decorated function in a family module.
