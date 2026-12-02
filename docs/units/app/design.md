+++
format_version = 1
id = "nai.app"
parent = "nai"
level = "application"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:f2e638def97c7b165692c51e1877ed4457fc64586a6a28adb3d0c9d1de0ca983", doc = "sha256:e18ae5025849377658618d11e30267f496ac2dba5dc2ad37621f066e7eeac910" }
+++

# nai package: design

Components (one subpackage or module group each):
- `core`: model client and structured output, workspace and verification gate, layout and manifest, coder and consult agents, the CLI and `nai doctor`, terminal output.
- `store`: SQLite persistence and migrations. `sched`: the runner, budgets, commands and recovery.
- `spec` and `build`: the spec pipeline and build pipeline, registered as runner plugins (`nai.spec`, `nai.build`).
- `langs`: per-language adapters behind one protocol. `exec`: the only way child processes run.
- `remote`: pull-based build workers. `tools`: tool registry and MCP server. `web`: dashboard.
- `service`: supervisor for web, runner and worker API. `eval`: benchmarks and the stub model server. `docs`: unit-docs tooling.

Processes: the runner is the only writer to the store (STO-3); the web process reads and enqueues
commands. The supervisor starts web, runner and optionally the worker API as children. Each generated
project lives in its own directory with a marker and a sha256 manifest, so it can move without the store.

Dependencies point downwards: pipelines use the runner, store, core and adapters; nothing in `core`
depends on a pipeline.
