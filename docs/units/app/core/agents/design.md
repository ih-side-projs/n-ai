+++
format_version = 1
id = "nai.app.core.agents"
parent = "nai.app.core"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:a9d9a072620b5fb1bfabddf786479377b55926ac4471990191820f4beb482d5f", doc = "sha256:2103ae4525909163f9bc9c2f4ae9c1d899805674f81c01e4b8fbecb1145b330f" }
+++

# Coder, consult and v1 orchestrator agents: design

`Coder.run` sends the system prompt, task, context files and a workspace tree, then loops until the model
stops calling tools, `max_steps` is reached, or prompt usage exceeds 90% of the coder context. The first
tool-free turn with no files touched gets one nudge; unknown tools and invalid arguments become `ERROR:`
strings; extra tools go to `tool_runner`, workspace tools to `Workspace.call`. It returns the final summary
plus the files it touched.

`ConsultThreads.consult` keeps one message list per conversation id (reset on demand), adds the message and
any context files, calls the reasoner, strips thinking, and drops the two oldest exchanges once usage passes
75% with more than six messages.

`Orchestrator` stores state in `.agent/state.json`. `run` compacts at 70% context, treats four consecutive
tool-free turns as `blocked`, and rejects `finish(success)` while `verification_problem()` reports a problem
(up to five times, then downgrades to `partial`). Tool exceptions become `ERROR:` strings; state is saved
after steps that call tools and again at the end, then `run` takes a final checkpoint. `session.save` writes
a temp file and replaces; `session.compact` asks the reasoner for a progress summary and keeps the system
prompt plus a reset message with the plan and file tree. `toolspec` only supplies schemas.
