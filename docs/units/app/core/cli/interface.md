+++
format_version = 1
id = "nai.app.core.cli"
parent = "nai.app.core"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.agents", "nai.app.core.layout", "nai.app.core.llm", "nai.app.core.text", "nai.app.core.workspace", "nai.app.docs", "nai.app.eval", "nai.app.langs.base", "nai.app.remote", "nai.app.sched", "nai.app.service", "nai.app.store", "nai.app.tools"]
interface_source = "code"
hashes = { code = "sha256:31dabd76608caccab4276a1106df38925b823eaeb027bc44f13a167b75943e71", doc = "sha256:a56bf9d6ac458ce18b04171ffec15a3c33de8a7bed32ef74b17789ccc16a922b" }
+++

# Command line and self-check: interface

Exposes the `nai` parser, the `register_subcommand` hook, the `nai doctor` check list and run functions, and
the `where`/`relocate`, `project` and `languages` entry points. It imports every subsystem to register
subcommands and to run integration checks; argv flows to the handlers, and `doctor` returns `CheckResult`s.

```nai-interface kind="cli" target="nai.cli:build_parser"
nai
  spec  [nargs=?]
  --workspace/-w WORKSPACE
  --output-dir OUTPUT_DIR
  --base-url BASE_URL
  --api-key API_KEY
  --reasoner REASONER
  --coder CODER
  --ctx CTX
  --coder-ctx CODER_CTX
  --max-tokens MAX_TOKENS
  --max-steps MAX_STEPS
  --coder-max-steps CODER_MAX_STEPS
  --cmd-timeout CMD_TIMEOUT
  --docker IMAGE
  --coder-bash
  --no-git
  --test-cmd CMD
  --no-gate
  --no-stream
  --hide-thinking
  --resume
  --list-models
  --config FILE
  --profile NAME
  --call-log FILE
  --doctor
```

```nai-interface kind="cli" target="nai.doctor:main"
nai doctor
  --json
  --strict
  --offline
  --worker NAME=PATH
```

```nai-interface kind="python-api" target="nai/cli.py::register_subcommand,nai/cli.py::build_parser,nai/cli.py::main,nai/doctor.py::CheckResult,nai/doctor.py::run_checks,nai/doctor.py::main,nai/layout_cli.py::where_main,nai/layout_cli.py::relocate_main,nai/project_cli.py::project_main,nai/langs_cli.py::languages_main"
# nai/cli.py::register_subcommand
def register_subcommand(name: str, fn: Callable[[list[str]], int | None]) -> None: ...
    # Later subsystems (`run`, `mcp`, `bench`, ...) add commands here; `nai <name> ...` calls fn(argv_rest).

# nai/cli.py::build_parser
def build_parser() -> argparse.ArgumentParser: ...

# nai/cli.py::main
def main(argv: list[str] | None=None) -> None: ...

# nai/doctor.py::CheckResult
@dataclass(frozen=True)
class CheckResult:
    # One check's outcome; ``warning`` means advisory (does not fail the run).
    name: str
    ok: bool
    detail: str
    warning: bool
    def to_dict(self) -> dict[str, object]: ...
        # JSON-friendly view used by ``nai doctor --json``.

# nai/doctor.py::run_checks
def run_checks(*, strict: bool=False, offline: bool=False, workers: tuple[tuple[str, str], ...]=()) -> list[CheckResult]: ...
    # Run every check; an individual check may fail without aborting the rest.

# nai/doctor.py::main
def main(argv: list[str] | None=None) -> int: ...
    # CLI entry point.

# nai/layout_cli.py::where_main
def where_main(argv: list[str] | None=None) -> int: ...

# nai/layout_cli.py::relocate_main
def relocate_main(argv: list[str] | None=None) -> int: ...

# nai/project_cli.py::project_main
def project_main(argv: list[str]) -> int: ...

# nai/langs_cli.py::languages_main
def languages_main(argv: list[str] | None=None) -> int: ...
    # Entry point for ``nai languages``.
```
