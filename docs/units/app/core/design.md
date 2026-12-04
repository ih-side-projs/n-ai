+++
format_version = 1
id = "nai.app.core"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "", doc = "sha256:e65965b9860ce5ece26dd7da7e87312b29af95d5c227c6cdc6d13a9e4bd6f717" }
+++

# Core library: design

Sub-components: `llm` (model client, config, structured output, prompts), `workspace` (confined file
tools, command runner, gate, path policy, git checkpoints), `layout` (deterministic project paths, root
guards, manifest), `agents` (coder, consult threads, v1 orchestrator and session), `cli` (argument
parsing, subcommand registry, `nai doctor`, project/layout/language CLIs), `text` (terminal output, text
helpers). Lower sub-components never import pipelines; `cli` imports everything to register subcommands.
