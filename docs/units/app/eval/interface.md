+++
format_version = 1
id = "nai.app.eval"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.build", "nai.app.core.llm", "nai.app.exec", "nai.app.sched", "nai.app.spec", "nai.app.store"]
interface_source = "code"
hashes = { code = "sha256:0824ed20b66d85d1068f7b4f3eeaf561c25a72733d2e76f595fbe228454704d4", doc = "sha256:d70c5d32da2d7611f434547a72be11ca57e30193e286f36445a2bbe5db92784b" }
+++

# Evaluation harness: interface

`bench_main` is the `nai bench` entry point. `BenchmarkHarness.run_single`/`run_suite` take spec paths and a model profile and return `BenchmarkResult` values; `generate_report`/`write_report` turn them into `BenchmarkReport` files. `load_benchmark_suite` returns a `BenchmarkSuite`.

The harness starts a store, scheduler runner and model client and writes only into its output workspace. `StubModelServer` and `StubServer` expose an OpenAI-compatible HTTP app or fixture so tests need no real model. The package re-exports the main classes.

```nai-interface kind="python-api" target="nai/eval/benchmarks.py,nai/eval/harness.py,nai/eval/reports.py"
# nai/eval/benchmarks.py
@dataclass
class BenchmarkSpec:
    # Specification for a single benchmark.
    id: str
    name: str
    description: str
    archetype: str
    size_grade: str
    spec_path: Path
    expected_files: list[str]
    expected_tests: list[str]
    complexity_score: float
    metadata: dict[str, Any]

@dataclass
class BenchmarkSuite:
    # A collection of benchmarks.
    name: str
    description: str
    benchmarks: list[BenchmarkSpec]
    def add_benchmark(self, spec: BenchmarkSpec) -> None: ...
    def filter(self, archetype: str | None=None, size_grade: str | None=None) -> BenchmarkSuite: ...

def load_benchmark_suite(suite_dir: str | Path) -> BenchmarkSuite: ...
    # Load a benchmark suite from a directory of spec files.

# re-exports: Any, Path, dataclass, field

# nai/eval/harness.py
@dataclass
class BenchmarkResult:
    # Result of a single benchmark run.
    benchmark_id: str
    benchmark_name: str
    model_profile: str
    model_id: str
    quantization: str | None
    started_at: str
    completed_at: str | None
    duration_seconds: float | None
    success: bool
    error: str | None
    metrics: dict[str, Any]
    artifacts: list[str]
    holdout: HoldoutResult | None
    pipeline_mode: str

@dataclass
class BenchmarkHarness:
    # Runs benchmarks against a model profile.
    benchmarks_dir: Path
    output_dir: Path
    nai_binary: str
    pipeline_mode: str
    holdout_timeout: int
    def discover_benchmarks(self) -> list[Path]: ...
        # Discover benchmark spec files.
    def run_single(self, benchmark_path: Path, model_profile: str, model_id: str | None=None, quantization: str | None=None, timeout: int=3600) -> BenchmarkResult: ...
        # Run a single benchmark.
    def run_suite(self, benchmark_suite: list[Path], model_profile: str, model_id: str | None=None, quantization: str | None=None, timeout: int=3600) -> list[BenchmarkResult]: ...
        # Run a suite of benchmarks.

def run_benchmark(benchmark_path: str | Path, model_profile: str, output_dir: str | Path, model_id: str | None=None, quantization: str | None=None, timeout: int=3600) -> BenchmarkResult: ...
    # Convenience function to run a single benchmark.

# re-exports: Any, HoldoutResult, Path, dataclass, datetime, discover_holdout, field, holdout_to_dict, run_holdout, timezone

# nai/eval/reports.py
@dataclass
class BenchmarkReport:
    # Complete benchmark report (EVAL-7).
    generated_at: str
    nai_version: str
    git_commit: str
    model_profile: str
    model_id: str
    quantization: str
    benchmark_suite: str
    results: list[BenchmarkResult]
    summary: dict[str, Any]
    def to_json(self) -> str: ...
    def to_markdown(self) -> str: ...

def generate_report(results: list[BenchmarkResult], model_profile: str, model_id: str, quantization: str, benchmark_suite: str, nai_version: str='unknown', git_commit: str='unknown') -> BenchmarkReport: ...
    # Generate a benchmark report from results.

def get_git_commit() -> str: ...
    # Get the current git commit hash.

def write_report(report: BenchmarkReport, output_dir: Path, format: str='both') -> tuple[Path, Path]: ...
    # Write report to files.

# re-exports: Any, BenchmarkResult, Path, asdict, dataclass, datetime, field, timezone
```

```nai-interface kind="python-api" target="nai/eval/cli.py,nai/eval/holdout.py,nai/eval/stub_server.py,nai/testing/stub_server.py"
# nai/eval/cli.py
def bench_main(argv: list[str]) -> int: ...
    # Entry point for `nai bench` command.

def register_bench_subcommand(register_fn: Callable[[str, Callable], None]) -> None: ...

# re-exports: BUILTIN_BENCHMARKS, BenchmarkHarness, Callable, Path, generate_report, get_git_commit, load_benchmark_suite, write_report

# nai/eval/holdout.py
@dataclass
class HoldoutResult:
    # Result of applying hold-out tests to a benchmark output.
    applied: bool
    total: int
    passed: int
    failed: int
    errors: list[str]
    output: str
    @property
    def pass_rate(self) -> float: ...
        # Pass rate.

def discover_holdout(spec_path: Path) -> Path | None: ...
    # Find hold-out tests referenced by a benchmark spec.

def run_holdout(holdout_path: Path, workspace: Path, timeout: int=300) -> HoldoutResult: ...
    # Copy hold-out tests into a temp copy of the workspace and run pytest.

def holdout_to_dict(result: HoldoutResult) -> dict[str, Any]: ...
    # Holdout to dict.

# re-exports: Any, LocalTarget, PHASE_RUN, Path, dataclass, field

# nai/eval/stub_server.py
@dataclass
class StubServerConfig:
    delay_range: tuple[float, float]
    error_rate: float
    error_codes: list[int]
    stream_chunk_size: int
    models: list[str]
    running_model: str | None

class ChatMessage(BaseModel):
    role: str
    content: str | None
    tool_calls: list[dict] | None

class ChatCompletionRequest(BaseModel):
    model: str
    messages: list[ChatMessage]
    max_tokens: int | None
    temperature: float | None
    stream: bool
    response_format: dict | None
    tools: list[dict] | None
    tool_choice: str | dict | None

class StubModelServer:
    # Scripted OpenAI-compatible stub server for deterministic testing.
    def __init__(self, config: StubServerConfig | None=None): ...
    def add_scripted_response(self, response: dict) -> None: ...
    def add_scripted_responses(self, responses: list[dict]) -> None: ...
    def create_app(self) -> FastAPI: ...
    def get_call_history(self) -> list[dict]: ...
    def reset(self) -> None: ...

class StubServer:
    def __init__(self, orch=None, consult=None, coder=None): ...
    def reply(self, *args, **kwargs): ...
    def call(self, *args, **kwargs): ...

# re-exports: BaseModel, FastAPI, HTTPException, Request, dataclass, deque, field

# nai/testing/stub_server.py
def call(name: str, **args) -> dict: ...

def reply(content: str | None=None, calls: list[dict] | None=None, reasoning: str | None=None, prompt_tokens: int | None=100, completion_tokens: int | None=10, finish_reason: str | None=None, first_token_delay: float=0.0, error: int | None=None) -> dict: ...

class StubServer:
    def __init__(self, orch=None, consult=None, coder=None, models=('r', 'c'), repeat_last=(), running_endpoint=True, swap_delay: float=0.0, classify=None): ...
    @property
    def url(self) -> str: ...
    def start(self) -> StubServer: ...
    def stop(self) -> None: ...
    def on(self, channel: str) -> list[dict]: ...
    def remaining(self, channel: str) -> int: ...

# re-exports: BaseHTTPRequestHandler, ThreadingHTTPServer
```
