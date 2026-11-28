# Service / daemon

nai ships a thin supervisor that starts and watches the existing programs. It
does not reimplement their logic — it spawns them as child processes.

## What it starts

| Child | Command | Purpose |
|-------|---------|---------|
| `web` | `python -m nai.web --host … --port …` | local dashboard |
| `runner` | `python -m nai run --db …` | scheduler / runner |
| jobs | `python -m nai <args>` | on-demand instances submitted via the CLI |
| `remote` (opt-in) | `python -m nai remote serve --db … --host … --port …` | worker API for remote build/test workers |

The supervisor also opens a Unix-domain control socket at `.nai/service.sock`
and writes logs to `.nai/logs/<name>.log`.

## Quick start

```bash
nai service start                  # detached: web + runner
nai service status                 # children, health, submitted jobs
nai service logs web -n 50         # tail the dashboard log
nai service logs runner            # tail the runner log
nai service restart runner         # restart one child (also revives a retired one)
nai service restart                # restart every child in place
nai service stop                   # graceful shutdown of all children
```

`nai service start` returns only once the supervisor's control socket answers; if
the supervisor exits during startup, the command fails and prints the end of
`service.log`. `--no-web` / `--no-runner` apply to detached starts as well.

To run in the foreground (for systemd, tmux or manual supervision):

```bash
nai service start --foreground
```

## Worker API (opt-in)

`nai remote serve` (the API remote workers poll for build/test tasks, see
[Remote workers](subsystems/remote-workers.md)) is not started by default. To
supervise it like the other children:

```bash
nai service start --remote             # binds 127.0.0.1:8765
NAI_REMOTE_HOST=100.64.0.7 nai service start --remote-insecure   # trusted network only
```

- `--remote` starts it on `NAI_REMOTE_HOST:NAI_REMOTE_PORT` (default
  `127.0.0.1:8765`). That suits an SSH tunnel; a non-loopback host is refused.
- `--remote-insecure` implies `--remote` and passes `--insecure-lan`, allowing a
  non-loopback bind without TLS. Use it only on a trusted network (a
  Tailscale/WireGuard address is the recommended choice). The service does not
  pass TLS certificates; for TLS, run `nai remote serve --certfile/--keyfile`
  yourself instead.
- A refused bind fails `nai service start` immediately instead of leaving a
  child that crash-loops into retirement.
- `NAI_SERVICE_REMOTE=1` / `NAI_SERVICE_REMOTE_INSECURE=1` are the environment
  forms (for a systemd unit, or so that `nai service restart` of a stopped
  service keeps the setting). Flags take precedence.
- The child is named `remote` (`nai service logs remote`, `restart remote`) and
  `status` shows its URL. If the database does not exist yet, it exits and the
  restart backoff retries it once the runner has created the store.

## Submitting new nai instances

The service includes a CLI interface for spawning fresh `nai` processes:

```bash
# one-shot submission
nai service exec brief.md -w ./workspace --no-stream

# inspect / cancel
nai service jobs
nai service job job-20261120-120000-abc123
nai service cancel job-20261120-120000-abc123

# interactive shell
nai service shell
nai> status
nai> jobs
nai> brief2.md -w ./ws2      # any non-command line is submitted as `nai ...`
nai> logs job-...            # tail that job's log
nai> exit
```

Submitted jobs get their own log file and are tracked by id. They are not
auto-restarted (a failed build should not silently repeat); use `nai service
exec` again to retry.

## Control protocol

The CLI talks to the supervisor over a newline-delimited JSON protocol on the
local socket. Commands: `status`, `logs`, `stop`, `restart`, `exec`, `jobs`,
`job`, `cancel`. You can use the Python client directly:

```python
from nai.service.protocol import request
from pathlib import Path

print(request(Path(".nai/service.sock"), "status"))
```

Only local processes can connect; the socket is removed on shutdown.

## Configuration

Environment variables (also accepted as CLI flags):

| Variable | Purpose |
|----------|---------|
| `NAI_STATE_DIR` | State/log/socket directory (default `.nai`) |
| `NAI_DB_PATH` | Store path |
| `NAI_WEB_HOST`, `NAI_WEB_PORT` | Dashboard bind address |
| `NAI_PYTHON` | Python interpreter for children (default current) |
| `NAI_SERVICE_NO_RESTART=1` | Disable auto-restart of crashed children |
| `NAI_SERVICE_REMOTE=1` | Supervise the worker API (same as `--remote`) |
| `NAI_SERVICE_REMOTE_INSECURE=1` | Same as `--remote-insecure` |
| `NAI_REMOTE_HOST`, `NAI_REMOTE_PORT` | Worker API bind address (default `127.0.0.1:8765`) |

Restart policy: up to 3 consecutive crash restarts per child with linear backoff
(2s, 4s, 6s, capped at 10s). Restarts are *scheduled*, not slept: while one child
waits out its backoff (`state: restarting`), the others are still supervised and
the control socket keeps answering. A child that stays up for 60s gets a fresh
budget, so occasional crashes weeks apart never retire it. A child that exhausts
its budget is retired (`state: disabled`) until `nai service restart NAME`.

Other housekeeping:

- **Logs** rotate when a child (re)starts and its log is over 20 MiB
  (`<name>.log.1` … `.3`). Tailing reads from the end of the file.
- **Submitted jobs**: the newest 50 finished jobs are kept for `jobs`/`logs`;
  older ones are dropped from the list (their log files stay on disk).
- **Supervisor log**: lifecycle events (start, crash, restart, retire, stop) go
  to stdout — `.nai/logs/service.log` when detached, the journal under systemd.

## Signals

| Signal | Effect |
|--------|--------|
| `SIGTERM`, `SIGINT` | stop: every child and running job gets `SIGTERM` at once, then `SIGKILL` after `stop_timeout` (15s) |
| `SIGHUP` | restart every child in place (systemd `ExecReload`) |

## Native service integration

See [`deploy/README.md`](../deploy/README.md) for a systemd unit and a launchd
example. When systemd/launchd supervises the daemon itself, run it with
`--foreground` (module entry point `python -m nai.service.daemon`).

## Safety notes

- The supervisor uses `start_new_session=True` and signals the whole process
  group on stop, so command children of the runner are stopped too.
- It never runs arbitrary model-generated code itself; it only spawns the
  approved entry points with the configured environment.
- A lock file (`.nai/service.lock`, `flock`) prevents two supervisors sharing a
  state directory. It is also how `start` decides whether a supervisor is alive,
  so a stale `service.pid` naming a reused pid, or a leftover socket after a
  crash, never blocks a start.
- The control socket is created owner-only (`0600`) at bind time.
- **Orphan reaping.** Live child pids and their argv are recorded in
  `.nai/service.children.json`. If a supervisor is killed without stopping its
  children (for example `SIGKILL` or an OOM kill), the next one stops any
  recorded process whose pid *and* full command line still match before starting
  its own children. Without this, an orphaned runner keeps `runner.lock` and the
  new runner crash-loops until it is retired. A reused pid running anything else
  is left alone.

Tests: `tests/service/` (uses short-lived fake child processes; no model or
network needed).
