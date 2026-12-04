+++
format_version = 1
id = "nai"
parent = ""
level = "project"
doc = "design"
status = "unreviewed"
hashes = { code = "", doc = "sha256:19152e586d6b253999e4fd973d88b0ae64990b32c170bf6202221148cadf904a" }
+++

# N-AI: design

One application, `nai` (see `nai.app`): a single Python package with several entry points that share the
same store and components. Splitting it per program would give shared components (the store, above all)
several parents.

Runtime environment it is designed for:
- One consumer GPU (8 GB VRAM) behind llama-swap and llama-server, OpenAI-compatible, with Qwen-family
  reasoning and coding models; at most one model resident, so model swaps are slow and are minimised by
  batching jobs per model. Small context windows (default 32768 tokens).
- Linux, macOS or WSL; Python 3.10+ (CI runs 3.10-3.12). macOS-only components build on a remote worker.
- Network: only the model server, workers the owner adds, and package indexes during dependency setup.

Tech stack: Python standard library first; FastAPI, Jinja2 and SSE for the dashboard; SQLite for all state;
the `openai` client for the model server; `jsonschema` for structured output. Generated projects may use any
of seven language adapters (Python, Swift, TypeScript, Go, Rust, C, C++).

Spec content lives in these unit docs (docs canonical); the store holds runtime state (jobs, attempts,
approvals, statuses, budgets) and a derived cache of the docs.
