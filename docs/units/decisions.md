+++
format_version = 1
id = "nai"
parent = ""
level = "project"
doc = "decisions"
status = "unreviewed"
hashes = { code = "", doc = "sha256:0a522c4b6843373b931fc6e7f12af32ecb35c2560039022c410cd0db8c22ec49" }
+++

# N-AI: decisions

- **D2** (2026-11-19) The root component map is generated as 3 candidates and selected; deeper levels use 1. Configured separately from the X9 limits.
- **D4** (2026-11-19) Same-model parallel slots are off: the runner's default concurrency is 1, because one GPU serves one model at a time.
- **D6** (2026-11-19) Consult side conversations with the reasoner exist only inside integrate and diagnose jobs, with transcripts stored as artifacts.
- **D8** (2026-11-19) Spec writing and coding use the same reasoner model id with separate sampling per job kind.
- **D9** (2026-11-19) Structured output uses JSON schema where the server supports it, then a grammar, then validate-and-repair.
- **DEC-nai-1** (2026-11-29) Unit docs are the canonical spec content; the database is derived from them and keeps runtime state only (docs/design/unit-docs.md).
- **DEC-nai-2** (2026-11-29) The v1 single-spec build (`nai SPEC.md -w DIR`) stays: it is small and `nai service exec` runs it.
- **DEC-nai-3** (2026-11-29) N-AI is documented as one application with one component per subsystem, so N-AI can import and build itself.
