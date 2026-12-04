+++
format_version = 1
id = "nai.app.core.llm"
parent = "nai.app.core"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:5d102bac6335839e230dae31f3d9a5df3b3b234a2453bbb0373cf499648e2bf4", doc = "sha256:4d4b64032e47974918ea55d353016ca89cd9f9ad068ae0517d0435d66f2ed3e7" }
+++

# Model client and structured output: design

`llm.py` transports: `LLM.chat` moves `temperature`/`top_p` into the call, forwards remaining sampling
keys (`top_k`, `grammar`, extras) in `extra_body`, probes `running_models()` before the call, and streams
via `_stream`, which joins reasoning, content and tool-call deltas into a `SimpleNamespace` reply.
Swap detection prefers `/running` (a model absent before the call is a swap); otherwise a streaming call
with prompt usage compares `first_token - prompt_tokens/prefill_tokens_per_second` with `swap_threshold`.
A failed probe backs off for 60 s. `ChatResult.__iter__` keeps the v1 `msg, usage, dt` unpacking.
Observers receive `CallRecord`s for failures too, and an observer exception is logged, never raised.
`finish == "length"` logs truncation; missing usage is estimated from the JSON message length and marked
`estimated`. `models.py` holds `RoleConfig`/`ModelProfile`; `from_dict` moves unknown keys into `extras`.
`config.py` implements precedence explicit > environment > TOML > defaults and caches nothing. In
`structured.py`, `call_structured_json` tries json-schema, then GBNF grammar, then validate-only;
`classify_constraint_error` switches mode only when the error names a constraint feature, and each invalid
reply appends assistant/user repair turns up to `max_repairs`. `promptstore.get` caches prompt files and
requires a `version` header and `---` separator.
