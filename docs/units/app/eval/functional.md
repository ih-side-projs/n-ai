+++
format_version = 1
id = "nai.app.eval"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Evaluation harness"
code_paths = ["nai/eval/*.py", "nai/testing/*.py"]
hashes = { code = "sha256:a4f62cfdefbfc803734d2513ccd031132e473d121ff20333a1de8aa6fb3aa440", doc = "sha256:0690eb2331e678f2f49847c78b1041014319ad44802a7f2ba198297b8cc27fc9" }
+++

# Evaluation harness

Benchmark suites, in-process pipeline runs, hold-out tests, reports and the scripted stub model servers used by tests.

It loads benchmark specs from a directory (or the built-in list), runs each through the v2 spec-to-build pipeline in-process or the legacy CLI, applies hold-out tests to a temp copy of the output, and writes JSON and markdown reports with model and environment identity. `nai.testing.stub_server` is the deterministic OpenAI-compatible server every subsystem test uses.

## Requirements

- **EVAL-1** A benchmark suite is a directory of markdown specs parsed for archetype and description, with size and complexity inferred, or the built-in list; specs can be filtered by archetype and size.
- **EVAL-2** A scripted OpenAI-compatible stub model server serves `/v1/chat/completions` (plain and streaming, tools, `response_format`), `/v1/models` and llama-swap-style `/running`; `nai/eval/stub_server.py` is the FastAPI variant and `nai/testing/stub_server.py` the stdlib fixture.
- **EVAL-3** A spec's `Holdout:` or `Holdout dir:` metadata names tests that are copied into a temp copy of a run's workspace and run with pytest; their pass rate is recorded and any failure fails the benchmark.
- **EVAL-6** `nai bench` runs a chosen suite with a chosen model profile, supports `--list`, archetype/size filters, `--mode v1|v2` and per-benchmark `--timeout`, and writes JSON and markdown reports.
- **EVAL-7** Reports record the model profile, model id, owner-entered quantisation, suite, nai version, git commit, per-benchmark pipeline mode and hold-out results.
