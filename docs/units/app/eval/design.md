+++
format_version = 1
id = "nai.app.eval"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:a4f62cfdefbfc803734d2513ccd031132e473d121ff20333a1de8aa6fb3aa440", doc = "sha256:152d70cca0361d20f6a253617c982f15e563ea200e7f9a64f86429288d74114f" }
+++

# Evaluation harness: design

`benchmarks.load_benchmark_suite` reads `*.md` in a directory and `_parse_benchmark_spec` takes the title, `Archetype:`, `Size:` and `Description:` lines, then infers archetype from keywords and size/complexity from the text length. The five `BUILTIN_BENCHMARKS` are descriptors; the CLI writes temporary spec files for them.

`BenchmarkHarness.run_single` creates a workspace per benchmark. In `v2` mode (default) `_run_v2_pipeline` opens a `Store` in the workspace, creates a project and root node from the brief, builds a `Runner` with the spec and build plugins, and runs it to drain against `LLAMA_SWAP_URL`; success requires the root node `done`. In `v1` mode it shells out to `nai <spec>`. Metrics come from `.nai/metrics.json` and a workspace file count.

`discover_holdout` reads the spec's `Holdout:`/`Holdout dir:` line; `run_holdout` copies the workspace to a temp directory, adds `holdout_tests/`, and runs pytest through a `LocalTarget`. A hold-out error or a pass rate below 1.0 fails the benchmark.

`reports.generate_report` summarises results and `write_report` writes timestamped JSON and markdown. `cli.bench_main` parses the flags, runs the suite and exits nonzero when any benchmark fails.

Two stub servers exist. `nai/eval/stub_server.py::StubModelServer` is a FastAPI app that returns scripted or generated tool/JSON/plain responses. `nai/testing/stub_server.py::StubServer` is a stdlib `ThreadingHTTPServer` fixture that classifies requests into `orch` (tools), `consult` (no tools) and `coder` channels, streams SSE, records every request and supports scripted errors and model-load delays.
