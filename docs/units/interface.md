+++
format_version = 1
id = "nai"
parent = ""
level = "project"
doc = "interface"
status = "unverified"
interface_source = "code"
hashes = { code = "", doc = "sha256:f76c57e4c5cc3df68b50743c133ae16c187cd5d3fb76564d4a276949d327a9c6" }
+++

# N-AI: interface

What N-AI exposes and uses outside the machine boundary. Details and machine-checked forms live in the
units named here.

Exposed:
- Command line: console scripts `nai`, `nai-web`, `nai-mcp`, `nai-bench`, `nai-service`, `nai-doctor` and
  `nai-worker` (from `pyproject.toml`). `nai` dispatches subcommands `run`, `service`, `mcp`, `bench`,
  `doctor`, `docs`, `project`, `where`, `relocate`, `languages`, `worker`, `remote`, and otherwise runs the v1
  single-spec build (`nai.app.core.cli`).
- Dashboard (UI): a local HTTP app with project, node, approval, escalation, log, metrics, model, tool,
  worker and service pages, JSON APIs and SSE logs. Loopback by default; a non-loopback bind needs
  `NAI_WEB_TOKEN` (`nai.app.web`).
- Worker API: `/worker/v1/*` on its own listener for pull-based build workers (`nai.app.remote`).
- MCP server over stdio exposing the tool registry (`nai.app.tools`).
- Service control socket: `.nai/service.sock`, owner-only JSON lines (`nai.app.service`).

Used:
- The model server's OpenAI-compatible API (`/v1/chat/completions`, `/v1/models`) plus llama-swap's
  `/running` and `/health` (`nai.app.core.llm`).
- Package indexes during dependency setup only, through the execution seam (`nai.app.exec`).
