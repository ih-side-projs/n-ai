+++
format_version = 1
id = "nai.app.build.tenv"
parent = "nai.app.build"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.exec"]
interface_source = "code"
hashes = { code = "sha256:50f107c99203277b6eb6efd90b6c7263f38578dd96d61faa88735755c61baa9c", doc = "sha256:b1e8980e52b3755fbf405a7b68d2f2d1740cc7896b1016fcb5ba8d5d31601a6e" }
+++

# Target environments: interface

`parse_target_env`, `format_env_block`, `load_api_notes` and `detect_stale_api` are called by the context-pack builder and the job handlers. `TargetEnvManager` is created by the handlers with the workspace's execution target and owns venv creation, command wrapping and the lint gate. `estimate_tokens` is the project-wide chars/4 estimate.

Data flows in from project settings and the workspace (lockfile, `.nai/apinotes`); commands run through `nai.app.exec`, and results return as `TargetEnv`, `LintResult` or stale-API records.

```nai-interface kind="python-api"
# nai/build/tenv.py
class TargetEnvError(RuntimeError):
    # Raised when target environment creation or validation fails.
    ...

@dataclass(frozen=True)
class TargetEnv:
    language: str
    python_version: str
    os_family: str
    packages: tuple[str, ...]
    lockfile_path: str | None
    offline: bool
    wheelhouse: str | None
    deprecation_allowlist: tuple[str, ...]
    lint_rules: tuple[str, ...]
    lint_max_findings: int
    type_checker: str
    api_notes_max_tokens: int
    venv_dir: str

@dataclass(frozen=True)
class LintResult:
    passed: bool
    findings: list[str]
    raw_output: str
    tools_run: list[str]

def estimate_tokens(text: str) -> int: ...
    # Deterministic token estimate without external tokenizers (X2).

def is_pinned_requirement(spec: str) -> bool: ...
    # Return True if requirement specifies an exact version or direct archive.

def canonical_package_name(spec: str) -> str: ...
    # Extract normalized package name from a requirement string.

def parse_target_env(project: dict[str, Any], workspace_root: Path | None=None) -> TargetEnv: ...
    # Extract TENV-1 target environment settings from a Project record.

def format_env_block(tenv: TargetEnv) -> str: ...
    # Fixed environment facts header for every context pack (TENV-4).

def load_api_notes(workspace_root: Path, tenv: TargetEnv, spec_text: str, contract: dict[str, Any] | None=None) -> str: ...
    # Load `.nai/apinotes/<package>.md` for mentioned packages up to token cap (TENV-5).

class TargetEnvManager:
    # Manages per-project virtualenvs, deprecation warning flags, and lint gates (TENV-2, TENV-3).
    def __init__(self, target: ExecutionTarget | None=None): ...
    def venv_path(self, workspace_root: Path, tenv: TargetEnv) -> Path: ...
    def venv_bin_dir(self, venv_path: Path) -> Path: ...
    def venv_python(self, workspace_root: Path, tenv: TargetEnv) -> Path: ...
    def ensure_env(self, workspace_root: Path, tenv: TargetEnv) -> Path: ...
        # Create or update the project virtualenv from pinned packages (TENV-2).
    def deprecation_warning_filters(self, tenv: TargetEnv) -> list[str]: ...
    def wrap_test_command(self, workspace_root: Path, tenv: TargetEnv, test_command: str) -> str: ...
        # Run test_command inside target venv with -W error::DeprecationWarning (TENV-2).
    def wrap_adapter_command(self, workspace_root: Path, tenv: TargetEnv, command: Any) -> str: ...
        # Wrap an adapter ``Command`` in the target environment.
    def command_argv(self, workspace_root: Path, tenv: TargetEnv, command: Any) -> tuple[list[str], dict[str, str]]: ...
        # Return ``(argv, env_overrides)`` for an adapter ``Command``.
    def command_argv_for_string(self, workspace_root: Path, tenv: TargetEnv, command: str) -> tuple[list[str], dict[str, str]]: ...
        # Like :meth:`command_argv` for a user-supplied command string.
    def run_lint_gate(self, workspace_root: Path, tenv: TargetEnv, target_paths: list[str], run_cmd: Callable[[str], tuple[int, str]] | None=None, run_argv: Callable[[list[str]], tuple[int, str]] | None=None) -> LintResult: ...
        # Run Ruff (UP, B) and optional type checker inside target environment (TENV-3).

def detect_stale_api(output_text: str, tenv: TargetEnv) -> list[dict[str, str]]: ...
    # Identify ImportError, AttributeError, or DeprecationWarning per package (TENV-6).

# re-exports: Any, Callable, ExecutionTarget, LocalTarget, PHASE_RUN, PHASE_SETUP, Path, RunResult, dataclass, field, needs_shell, shell_argv
```
