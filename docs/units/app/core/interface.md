+++
format_version = 1
id = "nai.app.core"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unverified"
interface_source = "code"
hashes = { code = "", doc = "sha256:ff54b91a6fa59c27eab279080ec8626ef2d025800dfa4d0962a85f79e90e789e" }
+++

# Core library: interface

Each sub-component's interface doc lists its machine-checked surface. Others use mainly:
`ModelClient`/`LLM` and `call_structured_json` (llm), `Workspace` (workspace), the `layout`, `paths` and
`manifest` modules (layout), `Coder` and `ConsultThreads` (agents), `register_subcommand` (cli) and
`terminal.log` (text).
