+++
format_version = 1
id = "nai.app.tools"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:e30f262dc0579f0c727de3bcbebb94153d9e0d678cb5c42f55c5984352636828", doc = "sha256:92c8893b659d55fb31678d59f1245ddd6c5b86f673dfc21ca9c93e6d11b31b35" }
+++

# Tool registry and MCP server: design

`ToolRegistry` is a process-wide singleton (`get_registry`). Its constructor registers the `list_tools` and `describe_tool` meta-tools. `register_tool` is a decorator factory: it reads `inspect.signature` and `get_type_hints`, converts each parameter with `_python_type_to_json_schema`, takes descriptions from a `param: text` line in the docstring, and stores a frozen `ToolSpec`. `register` rejects duplicate names. `to_openai_schema` and `to_mcp_schema` render the one definition for the two consumers.

`call_tool` validates required, unknown and typed arguments against the stored schema, installs a per-call sandbox in a `ContextVar`, runs the function in a forked child under `spec.timeout_seconds`, and truncates the string result. Any exception becomes `ERROR: <type>: <message>`.

`Sandbox` roots every path at `workspace_root`, always adds `outputs/`, and resolves paths before checking writable/read-only membership; escapes raise `SandboxError`. Its timeout path terminates and then kills the child process, because a thread cannot be killed. Network isolation is not enforced in-process. `create_sandbox_from_policy` maps an SS-CORE `PathPolicy` glob to concrete directories.

`MCPServer` handles JSON-RPC requests from a line-oriented stdio loop: `initialize`, `tools/list` (optional `allowlist`), `tools/call` (result text, `isError` on `ERROR:`), and ignores `notifications/initialized`. `nai/tools/cli.py::mcp_main` parses `-w/--workspace` and `--http` and runs the async server.

Edge: the registry holds callable tools, while the store's `tool_defs` table is the catalog read by the web page and `build.tools_bridge`. Nothing in production feeds the registry into that table, and the package does not export `call_tool`, so `build.tools_bridge` cannot currently execute a registered tool. Also `_python_type_to_json_schema` maps `Any` and unknown types to `{"type": "string"}`, so `write_json(data: Any)` is advertised as a string argument.
