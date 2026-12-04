# CLI reference

## Console scripts

| Script | Module | Purpose |
|--------|--------|---------|
| `nai` | `nai.cli:main` | v1 build CLI + subcommand dispatch |
| `nai run` | `nai.sched.cli:main` | long-running scheduler |
| `nai mcp` | `nai.tools.cli:mcp_main` | MCP server (stdio) |
| `nai-web` | `nai.web.server:main` | local FastAPI dashboard |
| `nai-bench` | `nai.eval.cli:bench_main` | benchmark runner |
| `nai-service` | `nai.service.cli:service_main` | service supervisor control CLI |
| `nai-doctor` | `nai.doctor:main` | operability self-check (DB, models, output root, toolchains, assets) |
| `nai-worker` | `nai.remote.worker:worker_main` | remote build/test worker (`init\|run\|doctor`) |

Subcommands are registered through `nai.cli.register_subcommand()`; `python -m nai`
uses the same dispatcher as the `nai` script.

## `nai doctor` — operability self-check

```bash
nai doctor                     # probe local toolchains and the model server
nai doctor --offline           # skip the model-server probe (no network)
nai doctor --strict            # warnings (models, toolchains) fail the run
nai doctor --worker mac=~/w    # also probe a worker root's toolchains
nai doctor --json              # machine-readable, includes "warning"
nai --doctor                   # v1-flag spelling
python -m nai.doctor
```

Checks subsystem imports, CLI subcommand registration, job-handler/planner
coverage against the real `PlanContext`, artifact kinds, schema artifacts,
package data (migrations, prompts, templates, knowledge packs and the vendored
C/C++ headers), a temporary SQLite store migration, the configured database file
(`NAI_DB_PATH`, read-only, applied vs bundled migrations), the resolved output
root (dangerous-path and writability guards), model-server reachability
(`GET <base_url>/models`, reporting the reasoner/coder ids) and the per-language
toolchains here, in `NAI_DOCKER_IMAGE` or on `--worker` roots. Exits non-zero
when a check fails; `WARN` lines are advisory unless `--strict` is given. Run it
first when subsystems pass their own tests but integration behaves unexpectedly,
and as the deployment gate before starting the service.

## `nai where` / `nai relocate` — project layout

```
nai where <project> [--db PATH] [--json]
nai relocate <project> <output-root> [--db PATH] [--force]
```

`where` resolves a project by id, slug or name and prints its stable slug,
`output_root`, project root and manifest status. `relocate` verifies every
tracked file against `.nai-manifest.json`, then moves the project to
`<output-root>/<slug>` and updates the store. Hand-edited files make
relocation fail unless `--force` explicitly accepts their current hashes.

New projects are created below an output root (precedence: `--output-dir`,
`NAI_OUTPUT_ROOT`, project settings, then the default `outputs/` directory next
to the store). The web form can only choose roots listed in
`NAI_OUTPUT_ROOTS`. Project files live at `<output-root>/<slug>/`; `.nai/`
holds only the database, logs, artifacts and snapshots.

## `nai project create` — Store-backed project

```
nai project create <name> [--brief TEXT|--brief-file FILE] [--output-dir DIR]
                          [--language ID] [--db PATH] [--json]
```

`--language` accepts only registered adapters (run `nai languages` for the
list); one language per project. Omitting it uses `python`.

Creates a project in the store with the deterministic layout
(`<output-root>/<slug>/`, `.nai-project`, `.nai-manifest.json`). The output
root follows the same precedence as `where`/`relocate`; `--brief -` reads the
brief from stdin. Exported projects reconstruct their tree on import:
`SPEC.md`, `contract.json`, `specs/<node-path>/SPEC.md`, source/test files and
a fresh manifest.

## `nai languages` — supported languages and toolchains

```
nai languages [--json] [--no-probe] [--worker NAME=PATH ...]
```

Prints the languages the registry supports (adapter, knowledge pack and
toolchain probe), then probes each declared tool (`python3 --version`,
`pytest --version`, `ruff --version` for Python; `swift --version`,
`swiftc --version`, `xcodebuild -version` for Swift) on this machine and on every
named worker root. Worker roots can also come from
`NAI_LANGUAGE_WORKERS=name=path,name=path`. A worker root's `.venv/bin` and
`bin` are searched before `PATH`, so a worker checkout's own tools win. The
command exits non-zero when a language is incomplete or a required tool is
missing, which makes it usable as a pre-flight check.

## `nai worker` / `nai remote` — remote build/test workers

```
nai worker add NAME [--capability CAP ...] [--capabilities a,b] [--toolchain NAME=VERSION ...] [--db PATH]
nai worker list [--json] [--db PATH]
nai worker revoke NAME_OR_ID [--db PATH]

nai remote serve [--db PATH] [--host 127.0.0.1] [--port 8765] [--snapshots DIR]
                 [--lease 60] [--certfile PEM --keyfile PEM] [--insecure-lan]
nai remote status [--json] [--limit N] [--db PATH]
```

`worker add` prints the bearer token exactly once; only its sha256 digest is
stored. `remote serve` is the worker API on its own listener: a non-loopback
bind requires TLS unless `--insecure-lan` is passed explicitly. `remote status`
summarises workers (online/offline/revoked) and recent tasks. On the worker
machine, `nai-worker init` writes a `worker.toml` (mode 0600) mapping recipe ids
to argv templates, `nai-worker doctor` checks the config, toolchain and server
handshake, and `nai-worker run` claims and runs tasks. See
[Remote workers](subsystems/remote-workers.md).

## `nai project import` — import a repo with unit docs

```
nai project import PATH [--root DIR] [--name NAME] [--output-dir DIR] [--db PATH] [--dry-run] [--json]
```

Deterministically ingests a local repository whose unit docs live in `docs/units/` or `specs/`. PATH must be
a local directory; a git repo must have a clean working tree and no repository config that names programs.
The repository is never written: N-AI keeps its own project directory, records the source and commit, creates
an import branch `nai/import-<date>` without checking it out, and starts the project paused. Importing again
updates only units whose docs changed (matched by frontmatter id). Validation errors import nothing.
`--dry-run` shows what would change. Exit code 1 when refused or invalid.

## `nai docs` — unit docs

```
nai docs [--repo DIR] [--root DIR] scaffold ID --level project|application|component --title T
                                            [--parent ID] [--code PTR]... [--test PTR]... [--language L]
nai docs check [--json] [--strict] [--fast] [-v]
nai docs index [--check]
nai docs pack UNIT [--changing-interface] [--with-code] [--job-kind K] [--json | --table]
nai docs show POINTER|UNIT
nai docs stale [--json]
nai docs ack UNIT... | --all
nai docs sync [UNIT...]
```

Per-unit docs (`functional.md`, `design.md`, `interface.md`, optional `decisions.md`) live in a
spec tree that mirrors the unit tree: `docs/units/` for N-AI itself, `specs/` in a project. A
pointer is `path`, `glob/**`, or `path::Symbol` / `path::Class.method`.

- `check` validates frontmatter, prose caps, links, code pointers, generated interface blocks,
  `uses` against Python imports, requirement IDs, staleness and `INDEX.md`. It exits 1 on
  errors (and on warnings with `--strict`). It runs in CI and as the `unit-docs` doctor check.
- `pack` prints a unit's context pack under the loading rule, with a token table on stderr.
  It exits 1 when the pack exceeds `max_pack_tokens`.
- `sync` regenerates interface blocks from code; `ack` records doc and code hashes once the docs
  are accurate; `stale` lists docs whose text or code changed since.
- Limits (prose caps, block sizes, pack size) and requirement-ID prefixes are configured in
  `<docs root>/nai-docs.toml`.

See [the unit docs design](design/unit-docs.md).

## `nai service` — background service

```
nai service start [--foreground] [--no-web] [--no-runner] [--remote | --remote-insecure]
nai service status [--json]
nai service stop
nai service restart [web|runner|job-id]   # no name: every child, in place
nai service logs [web|runner|service|job-id] [-n N]
nai service exec [--name ID] <nai arguments>
nai service jobs
nai service cancel ID
nai service shell
```

`start` is detached by default and waits until the supervisor answers on its
control socket (it fails, with the tail of `service.log`, if the supervisor
exits); `--foreground` runs the supervisor in the current terminal (use this
under systemd/launchd). `restart NAME` also revives a child retired after too
many crashes; `restart` with no name restarts every child in place (equivalent
to `SIGHUP` / `systemctl reload`). `--remote` also supervises the worker API
(`nai remote serve`) on `NAI_REMOTE_HOST:NAI_REMOTE_PORT`, loopback only;
`--remote-insecure` implies `--remote` and allows a non-loopback bind without
TLS (`--insecure-lan`). `exec` submits a new
`python -m nai <args>` instance as a tracked job. `shell` is an interactive
submission shell. See [Service / daemon](service.md).

## `nai` — build from a spec

```
nai [SPEC.md|-] [options]
```

Key options:

| Option | Meaning |
|--------|---------|
| `-w, --workspace DIR` | Workspace directory (default `./workspace`) |
| `--config FILE` | TOML config |
| `--profile NAME` | Model profile |
| `--base-url`, `--api-key` | Local model server |
| `--reasoner`, `--coder` | Model id overrides |
| `--ctx`, `--coder-ctx`, `--max-tokens` | Context/token overrides |
| `--docker IMAGE` | Run commands in a persistent, hardened container |
| `--coder-bash` | Give the coder the `run_command` tool |
| `--test-cmd CMD` | Required verification command (repeatable) |
| `--no-gate`, `--resume` | Disable verification / resume saved state |
| `--call-log FILE` | Append every model call as JSONL |
| `--list-models` | Print `/v1/models` and exit |

Exit codes: 0 success, 1 blocked/partial or configuration error, 130 interrupted.

## `nai run` — scheduler

```
nai run [--db PATH] [options]
```

| Option | Meaning |
|--------|---------|
| `--db PATH` | SQLite store (default `.nai/nai.sqlite3`) |
| `--state-dir DIR` | Where `runner.json` and `runner.lock` live |
| `--drain` | Exit when the queue is empty |
| `--until WHEN` | Stop starting jobs after local time `HH:MM` or ISO datetime |
| `--window HH:MM-HH:MM` | Only start jobs in a local-time window (repeatable) |
| `--concurrency N` | Jobs at once (default 1) |
| `--max-consecutive N` | Cap jobs per model before switching |
| `--max-batch-seconds N` | Cap seconds on one model before switching |
| `--poll N` | Idle poll interval |
| `--plugin MODULE` | Plugin module with `register(runner)` (default `nai.spec`, `nai.build`) |
| `--no-call-artifacts` | Do not store full prompts/replies |
| `--backup-dir`, `--backup-keep` | Daily SQLite backups |

Ctrl-C once: finish running jobs then stop. Ctrl-C twice: cancel and requeue.

## `nai mcp` — MCP server

```
nai mcp -w DIR
```

Serves the tool registry over stdio using MCP `initialize`, `tools/list` and
`tools/call`. HTTP transport is not implemented. Tools are sandbox-confined to
the workspace; writes default to `outputs/`.

## `nai-web` — dashboard

Configured entirely through environment variables:

```bash
NAI_DB_PATH=.nai/nai.sqlite3 \
NAI_WEB_TOKEN=secret \
NAI_WEB_HOST=127.0.0.1 NAI_WEB_PORT=8080 \
nai-web
```

Pages: `/`, `/projects/{id}`, node detail and `/nodes/{id}/edit`, `/approvals`,
`/escalations`, `/tools`, `/models`, `/projects/{id}/logs`, `/metrics`,
`/artifacts`. JSON API under `/api/...`; OpenAPI docs at `/api/docs`.

## `nai-bench` — benchmarks

```
nai-bench [SUITE] --profile NAME [options]
```

| Option | Meaning |
|--------|---------|
| `SUITE` | `builtin` (default) or directory of `*.md` specs |
| `--list` | List benchmarks and exit |
| `--reasoner`, `--coder` | Model id overrides |
| `--quantization TEXT` | Recorded in the report |
| `--timeout N` | Seconds per benchmark (default 3600) |
| `--archetype`, `--size` | Filter the suite |
| `--workspace DIR` | Output directory (default `./bench_output`) |
| `--output-format json|markdown|both` | Report format |

Reports include model ids, quantization notes, prompt versions, git commit and
per-benchmark timings.

## Library entry points

```python
from nai.store import Store
from nai.sched import Runner, JobResult
from nai.spec import register as register_spec
from nai.build import register as register_build
from nai.tools import get_registry, Sandbox
from nai.web import create_app, WebSettings
from nai.eval import BenchmarkHarness, generate_report
```

See [API reference](api-reference.md).
