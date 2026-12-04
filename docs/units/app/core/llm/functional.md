+++
format_version = 1
id = "nai.app.core.llm"
parent = "nai.app.core"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Model client and structured output"
code_paths = ["nai/llm.py", "nai/models.py", "nai/config.py", "nai/structured.py", "nai/promptstore.py", "nai/prompts/__init__.py", "nai/prompts/*.txt"]
hashes = { code = "sha256:5d102bac6335839e230dae31f3d9a5df3b3b234a2453bbb0373cf499648e2bf4", doc = "sha256:4ee9b06a918a70da8ba7a6f26de72d9820df25484b3333a3f54a929c7f69a28a" }
+++

# Model client and structured output

Model client, profiles, configuration, structured output and versioned prompts.

`LLM` is one streaming chat-completion call against an OpenAI-compatible llama-swap server; `ModelClient`
adds the reasoner/coder roles of a `ModelProfile`, and `Config` resolves CLI, environment, TOML and built-in
defaults (X7). `call_structured_json` constrains replies to a JSON schema with a fallback chain, `CallRecord`
observers log every call (X6), and `promptstore` loads versioned prompt files.

## Requirements

- **CORE-2** `LLM.chat` forwards a `response_format` or `grammar`, returns prompt/completion usage (estimated when the server omits it), and reports a model swap from llama-swap's `/running` endpoint or, while streaming, from first-token latency corrected for estimated prefill.
- **CORE-7** `ModelClient` takes model id, context size, max tokens and sampling from a `ModelProfile` role, with per-call overrides; no other module hard-codes them.
