"""Thin supervisor daemon: starts and watches the web UI, runner, and on-demand nai jobs."""
from __future__ import annotations

import fcntl
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

from .config import ServiceConfig
from .process import ManagedProcess, _now, tail_file
from .protocol import read_request, write_response

_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


class ServiceAlreadyRunning(RuntimeError):
    """Another supervisor holds the state directory's lock."""
    pass


class ServiceNotRunning(RuntimeError):
    """No supervisor is serving the state directory."""
    pass


def _log(message: str) -> None:
    """Supervisor log line: service.log when detached, the journal under systemd/launchd."""
    print(f"{_now()} service: {message}", flush=True)


def _process_argv(pid: int) -> list[str] | None:
    """Best-effort argv of a live process, or None when it cannot be read."""
    proc = Path(f"/proc/{pid}/cmdline")
    if proc.exists():
        try:
            raw = proc.read_bytes()
        except OSError:
            return None
        return [part.decode("utf-8", errors="replace") for part in raw.split(b"\0") if part]
    try:  # macOS / BSD: no /proc; `ps` joins argv with spaces, which is enough for an exact match below
        out = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True,
                             timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    text = out.stdout.strip()
    return text.split() if out.returncode == 0 and text else None


def _same_command(actual: list[str] | None, recorded: list[str]) -> bool:
    if not actual:
        return False
    expected = [part for part in recorded if part]
    return actual == expected or actual == " ".join(expected).split()


class ServiceDaemon:
    """Supervises child processes and answers control requests on a Unix socket."""

    def __init__(self, config: ServiceConfig):
        """Initialize the object."""
        self.config = config
        self.state_dir = config.state_dir
        self.state_dir.mkdir(parents=True, exist_ok=True)
        config.log_dir.mkdir(parents=True, exist_ok=True)
        self.children: dict[str, ManagedProcess] = {}
        self.jobs: dict[str, ManagedProcess] = {}
        self._stop = threading.Event()
        self._reload = threading.Event()
        # _jobs_lock guards the jobs dict (short holds only). _ops_lock serialises lifecycle operations on
        # supervised processes (manual restarts vs. the watch loop's crash restarts), so a child is never
        # started twice; the watch loop only tries it and skips a tick when a control request holds it.
        self._jobs_lock = threading.Lock()
        self._ops_lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._server: socket.socket | None = None
        self._lock_fh: IO[str] | None = None
        self._detached: subprocess.Popen | None = None
        self._recorded: frozenset[tuple[str, int]] = frozenset()
        self.started_at: str | None = None
        self._build_children()

    # ---------------------------------------------------------------- build children
    def _process(self, name: str, command: list[str], *, auto_restart: bool) -> ManagedProcess:
        return ManagedProcess(
            name=name,
            command=command,
            cwd=Path.cwd(),
            env=self.config.child_env(),
            log_path=self.config.log_dir / f"{name}.log",
            auto_restart=auto_restart,
            restart_limit=self.config.restart_limit,
            restart_backoff=self.config.restart_backoff,
            stop_timeout=self.config.stop_timeout,
            stable_seconds=self.config.stable_seconds,
            log_max_bytes=self.config.log_max_bytes,
            log_backups=self.config.log_backups,
        )

    def _build_children(self) -> None:
        py = self.config.python or sys.executable
        if self.config.start_web:
            self.children["web"] = self._process(
                "web", [py, "-m", "nai.web", "--host", self.config.web_host, "--port", str(self.config.web_port)],
                auto_restart=self.config.auto_restart)
        if self.config.start_runner:
            self.children["runner"] = self._process(
                "runner", [py, "-m", "nai", "run", "--db", str(self.config.effective_db_path), *self.config.runner_args],
                auto_restart=self.config.auto_restart)
        if self.config.start_remote:
            # Opt-in worker API. If the database does not exist yet, `remote serve` exits; the restart backoff
            # covers the moment until the runner has created it.
            self.children["remote"] = self._process(
                "remote", [py, "-m", "nai", "remote", "serve", "--db", str(self.config.effective_db_path),
                           "--host", self.config.remote_host, "--port", str(self.config.remote_port),
                           *(["--insecure-lan"] if self.config.remote_insecure_lan else [])],
                auto_restart=self.config.auto_restart)

    def _jobs_snapshot(self) -> dict[str, ManagedProcess]:
        with self._jobs_lock:
            return dict(self.jobs)

    # ---------------------------------------------------------------- single instance
    def acquire_lock(self) -> None:
        """Take the state directory's flock; the OS releases it if this process dies."""
        path = self.config.lock_path
        fh = open(path, "a+")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            fh.seek(0)
            holder = fh.read().strip() or "unknown"
            fh.close()
            raise ServiceAlreadyRunning(f"service already running (pid {holder})") from exc
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        self._lock_fh = fh
        self.config.pid_path.write_text(str(os.getpid()), encoding="utf-8")

    def release_lock(self) -> None:
        """Release lock."""
        if self._lock_fh:
            try:
                fcntl.flock(self._lock_fh, fcntl.LOCK_UN)
                self._lock_fh.close()
            finally:
                self._lock_fh = None
        try:
            self.config.pid_path.unlink()
        except OSError:
            pass

    def _daemon_alive(self) -> bool:
        """True if a live supervisor holds the lock. The flock is authoritative: a pid file can name a reused
        pid and a socket file can outlive a crash, but the lock disappears with its holder."""
        path = self.config.lock_path
        if not path.exists():
            return False
        try:
            fh = open(path, "a+")
        except OSError:
            return False
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        else:
            fcntl.flock(fh, fcntl.LOCK_UN)
            return False
        finally:
            fh.close()

    # ---------------------------------------------------------------- orphan bookkeeping
    def _record_children(self, *, force: bool = False) -> None:
        """Persist live child pids + argv so a supervisor restarted after a crash can reap what it left behind."""
        procs = [*self.children.values(), *self._jobs_snapshot().values()]
        live = [(p.name, p.pid, p.command) for p in procs if p.running and p.pid]
        key = frozenset((name, pid) for name, pid, _ in live)
        if key == self._recorded and not force:
            return
        payload = [{"name": name, "pid": pid, "argv": argv} for name, pid, argv in live]
        tmp = self.config.children_path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(tmp, self.config.children_path)
            self._recorded = key
        except OSError as exc:
            _log(f"cannot record child pids: {exc}")

    def reap_orphans(self) -> list[int]:
        """Stop children recorded by a previous supervisor that died without stopping them.

        Only a process whose pid *and* full argv match the record is touched, so a reused pid is left alone.
        Without this, an orphaned runner keeps runner.lock and the new runner crash-loops until retired."""
        path = self.config.children_path
        try:
            records = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        targets: list[int] = []
        for rec in records if isinstance(records, list) else []:
            try:
                pid, argv = int(rec["pid"]), [str(a) for a in rec["argv"]]
            except (KeyError, TypeError, ValueError):
                continue
            if pid <= 1 or pid == os.getpid():
                continue
            if not _same_command(_process_argv(pid), argv):
                continue
            _log(f"stopping orphaned {rec.get('name', '?')} (pid {pid}) left by a previous supervisor")
            targets.append(pid)
            self._kill_group(pid, signal.SIGTERM)
        deadline = time.monotonic() + self.config.stop_timeout
        for pid in targets:
            while time.monotonic() < deadline and self._alive(pid):
                time.sleep(0.1)
            if self._alive(pid):
                self._kill_group(pid, signal.SIGKILL)
        try:
            path.unlink()
        except OSError:
            pass
        return targets

    @staticmethod
    def _alive(pid: int) -> bool:
        try:
            done, _ = os.waitpid(pid, os.WNOHANG)  # reap if it happens to be our own child
            if done == pid:
                return False
        except ChildProcessError:
            pass
        except OSError:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        argv = _process_argv(pid)
        return argv is None or bool(argv)  # a zombie has an empty cmdline

    @staticmethod
    def _kill_group(pid: int, sig: int) -> None:
        try:
            if os.getpgid(pid) == pid:  # children are session leaders (start_new_session=True)
                os.killpg(pid, sig)
            else:
                os.kill(pid, sig)
        except (OSError, ProcessLookupError):
            pass

    # ---------------------------------------------------------------- control socket
    def _serve_control(self) -> None:
        sock_path = self.config.socket_path
        try:
            sock_path.unlink()
        except OSError:
            pass
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        # Create the socket owner-only from the start: a chmod after bind leaves a window where other local
        # users could connect.
        old_umask = os.umask(0o177)
        try:
            server.bind(str(sock_path))
        finally:
            os.umask(old_umask)
        try:
            sock_path.chmod(0o600)
        except OSError:
            pass
        server.listen(16)
        server.settimeout(0.5)
        self._server = server
        try:
            while not self._stop.is_set():
                try:
                    conn, _ = server.accept()
                except TimeoutError:
                    continue
                except OSError:
                    break
                threading.Thread(target=self._handle_conn, args=(conn,), daemon=True).start()
        finally:
            server.close()
            self._server = None
            try:
                sock_path.unlink()
            except OSError:
                pass

    def _handle_conn(self, conn: socket.socket) -> None:
        try:
            req = read_request(conn)
            if req is None:
                return
            cmd = str(req.get("cmd", ""))
            args = req.get("args") or {}
            try:
                data = self.dispatch(cmd, args)
                write_response(conn, ok=True, data=data)
            except Exception as exc:  # noqa: BLE001 - control protocol reports errors as data
                write_response(conn, ok=False, error=f"{type(exc).__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            try:
                write_response(conn, ok=False, error=f"protocol error: {exc}")
            except OSError:
                pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def dispatch(self, cmd: str, args: dict[str, Any]) -> Any:
        """Handle a control command. Also usable directly in tests."""
        if cmd == "status":
            return self.status()
        if cmd == "logs":
            return self.tail_log(str(args.get("name") or ""), int(args.get("lines", 100)))
        if cmd == "stop":
            threading.Thread(target=self._delayed_stop, daemon=True).start()
            return {"stopping": True}
        if cmd == "restart":
            return self.restart_component(str(args.get("name") or ""))
        if cmd == "exec":
            argv = args.get("argv") or []
            if isinstance(argv, str):
                argv = argv.split()
            if not argv:
                raise ValueError("exec needs argv")
            return self.spawn_job([str(a) for a in argv], name=args.get("name"))
        if cmd == "jobs":
            return {"jobs": {jid: proc.status() for jid, proc in self._jobs_snapshot().items()}}
        if cmd == "job":
            job = self._jobs_snapshot().get(str(args.get("id", "")))
            if not job:
                raise KeyError("unknown job")
            return job.status()
        if cmd == "cancel":
            job = self._jobs_snapshot().get(str(args.get("id", "")))
            if not job:
                raise KeyError("unknown job")
            was_running = job.running
            job.stop()
            return {"cancelled": was_running, "state": job.poll()}
        raise ValueError(f"unknown command: {cmd}")

    def _delayed_stop(self) -> None:
        time.sleep(0.1)
        self._stop.set()

    # ---------------------------------------------------------------- lifecycle helpers
    def status(self) -> dict[str, Any]:
        """Status."""
        health = None
        try:
            from ..sched.health import read_health

            health = read_health(self.state_dir)
        except Exception:
            pass
        return {
            "running": True,
            "pid": os.getpid(),
            "started_at": self.started_at,
            "state_dir": str(self.state_dir),
            "db": str(self.config.effective_db_path),
            "socket": str(self.config.socket_path),
            "web_url": f"http://{self.config.web_host}:{self.config.web_port}",
            "remote_url": (f"http://{self.config.remote_host}:{self.config.remote_port}"
                           if self.config.start_remote else None),
            "remote_insecure_lan": self.config.start_remote and self.config.remote_insecure_lan,
            "children": {name: proc.status() for name, proc in self.children.items()},
            "jobs": {jid: proc.status() for jid, proc in self._jobs_snapshot().items()},
            "runner_health": health,
        }

    def tail_log(self, name: str, lines: int = 100) -> str:
        """Tail log."""
        if name in self.children:
            return self.children[name].tail_log(lines)
        job = self._jobs_snapshot().get(name)
        if job:
            return job.tail_log(lines)
        if name in ("service", "daemon", ""):
            return tail_file(self.config.log_dir / "service.log", lines)
        # Prevent path traversal via explicit log filenames
        if not _SAFE_NAME.fullmatch(name):
            raise ValueError("invalid log name")
        path = self.config.log_dir / f"{name}.log"
        if path.resolve().parent != self.config.log_dir.resolve() or not path.is_file():
            raise KeyError(f"unknown log: {name}")
        return tail_file(path, lines)

    def restart_component(self, name: str) -> dict[str, Any]:
        """Restart one child or job; an empty name (or 'all') restarts every child in place.

        Restarting in place (rather than re-spawning the supervisor) behaves the same under systemd/launchd."""
        if name in ("", "all"):
            with self._ops_lock:
                procs = list(self.children.values())
                for proc in procs:
                    proc.signal_stop()
                self._wait_all(procs)
                for proc in procs:
                    proc.restart()  # already exited, so this is just reset + start
            _log("restarted all children" if procs else "restart requested, but no children are configured")
            self._record_children()
            return {"restarted": sorted(self.children)}
        target = self.children.get(name) or self._jobs_snapshot().get(name)
        if target is None:
            raise KeyError(f"unknown component: {name}")
        with self._ops_lock:
            target.restart()
        _log(f"restarted {name} (pid {target.pid})")
        self._record_children()
        return {"restarted": name}

    @staticmethod
    def _validate_job_name(name: str) -> str:
        """Job ids become log filenames; restrict to a safe character set."""
        if not name or not _SAFE_NAME.fullmatch(name):
            raise ValueError("invalid job name: use letters, digits, '.', '_' or '-' (max 64 chars)")
        if name in (".", "..") or name.startswith("."):
            raise ValueError("invalid job name")
        return name

    def spawn_job(self, argv: list[str], name: str | None = None) -> dict[str, Any]:
        """Spawn a new `nai ...` instance as a supervised job."""
        if self._stop.is_set():
            raise RuntimeError("service is stopping")
        py = self.config.python or sys.executable
        job_id = self._validate_job_name(name) if name else \
            f"job-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        if job_id in self.children:
            raise ValueError(f"job id clashes with a child process: {job_id}")
        # Extra guard: the resolved log path must stay inside the log directory.
        log_dir = self.config.log_dir.resolve()
        log_path = (log_dir / f"{job_id}.log").resolve()
        if log_path.parent != log_dir:
            raise ValueError("invalid job name: path escape")
        proc = self._process(job_id, [py, "-m", "nai", *argv], auto_restart=False)
        with self._jobs_lock:
            if job_id in self.jobs:
                raise ValueError(f"duplicate job id: {job_id}")
            self.jobs[job_id] = proc  # reserve the id before starting, so two requests cannot both start it
        try:
            proc.start()
        except Exception:
            with self._jobs_lock:
                self.jobs.pop(job_id, None)
            raise
        _log(f"job {job_id} started (pid {proc.pid}): nai {' '.join(argv)}")
        self._record_children()
        return {"id": job_id, "pid": proc.pid, "command": proc.command}

    # ---------------------------------------------------------------- main loop
    def _watch_children(self, now: float | None = None) -> None:
        """One supervision pass. Never sleeps: crash restarts are scheduled, not waited for, so one crashing
        child cannot stall supervision of the others or the control socket's restart/cancel requests."""
        now = time.monotonic() if now is None else now
        if not self._ops_lock.acquire(blocking=False):
            return  # a control request is restarting something; look again next tick
        try:
            for name, proc in self.children.items():
                if proc.next_restart_at is not None:
                    if now >= proc.next_restart_at:
                        try:
                            proc.start()
                            _log(f"{name} restarted (pid {proc.pid}, restart {proc.restarts}/{proc.restart_limit})")
                        except OSError as exc:
                            _log(f"{name} failed to restart: {exc}")
                            if proc.restarts >= proc.restart_limit:
                                proc.retire()
                            else:
                                proc.schedule_restart(now)  # a failed start costs one restart, like a crash
                    continue
                state = proc.poll()
                if state == "running":
                    if proc.restarts and proc.uptime() >= proc.stable_seconds:
                        proc.restarts = 0  # stayed up: grant a fresh crash budget
                elif state == "crashed":
                    if proc.auto_restart and proc.restarts < proc.restart_limit:
                        delay = proc.schedule_restart(now)
                        _log(f"{name} crashed ({proc.last_error}); restarting in {delay:.0f}s")
                    else:
                        proc.retire()
                        _log(f"{name} crashed ({proc.last_error}); restart budget exhausted, retired. "
                             f"Use `nai service restart {name}` after fixing the cause.")
        finally:
            self._ops_lock.release()
        self._prune_jobs()
        self._record_children()

    def _prune_jobs(self) -> None:
        """Keep only the newest `job_history` finished jobs, so a long-lived service does not grow forever."""
        with self._jobs_lock:
            finished = [(p.started_mono or 0.0, jid) for jid, p in self.jobs.items() if not p.running]
            excess = len(finished) - max(0, self.config.job_history)
            for _, jid in sorted(finished)[:max(0, excess)]:
                self.jobs.pop(jid, None)

    def _wait_all(self, procs: list[ManagedProcess]) -> None:
        """Wait for already-signalled processes against one shared deadline."""
        deadline = time.monotonic() + self.config.stop_timeout
        for proc in procs:
            proc.wait_stopped(max(0.0, deadline - time.monotonic()))

    def shutdown_children(self) -> None:
        """Stop every child and running job in parallel: SIGTERM all, then wait against one deadline.

        Stopping them one by one took up to stop_timeout *per child*, longer than `nai service stop` and
        systemd's TimeoutStopSec waited."""
        with self._ops_lock:
            procs = [*self.children.values(), *(p for p in self._jobs_snapshot().values() if p.running)]
            for proc in procs:
                proc.signal_stop()
            self._wait_all(procs)

    def run_forever(self) -> int:
        """Supervisor main loop (blocking)."""
        self.acquire_lock()
        self.started_at = _now()
        _log(f"supervisor started (pid {os.getpid()}, state {self.state_dir})")
        self.reap_orphans()
        thread = threading.Thread(target=self._serve_control, daemon=True)
        thread.start()
        for name, proc in self.children.items():
            try:
                proc.start()
                _log(f"{name} started (pid {proc.pid})")
            except OSError as exc:
                _log(f"{name} failed to start: {exc}")
                proc.retire()
        self._record_children(force=True)

        def on_signal(signum, frame):
            """SIGINT/SIGTERM stop the supervisor; SIGHUP (systemd ExecReload) restarts the children."""
            if signum == signal.SIGHUP:
                self._reload.set()
            else:
                self._stop.set()

        old = {}
        try:
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                old[sig] = signal.signal(sig, on_signal)
        except ValueError:
            pass  # not main thread (tests)

        try:
            while not self._stop.is_set():
                if self._reload.is_set():
                    self._reload.clear()
                    _log("SIGHUP: restarting children")
                    try:
                        self.restart_component("")
                    except Exception as exc:  # noqa: BLE001 - a failed reload must not kill the supervisor
                        _log(f"reload failed: {type(exc).__name__}: {exc}")
                self._watch_children()
                self._stop.wait(self.config.poll_interval)
        finally:
            _log("stopping children")
            for sig, handler in old.items():
                try:
                    signal.signal(sig, handler)
                except ValueError:
                    pass
            self.shutdown_children()
            # Control thread is a daemon thread: clean up the socket here too
            for path in (self.config.socket_path, self.config.children_path):
                try:
                    path.unlink()
                except OSError:
                    pass
            self.release_lock()
            _log("supervisor stopped")
        return 0

    def start_detached(self) -> int:
        """Spawn a detached supervisor process and return its PID."""
        if self._daemon_alive():
            raise ServiceAlreadyRunning("service already running; run `nai service status` first")
        # Stale artifacts from a crash: remove them and continue (orphaned children are reaped by the new daemon).
        for path in (self.config.socket_path, self.config.pid_path):
            try:
                path.unlink()
            except OSError:
                pass
        py = self.config.python or sys.executable
        log_path = self.config.log_dir / "service.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(log_path, "ab", buffering=0)
        try:
            self._detached = subprocess.Popen(
                [py, "-m", "nai.service.daemon", "--state-dir", str(self.config.state_dir),
                 "--host", self.config.web_host, "--port", str(self.config.web_port),
                 *([] if self.config.start_web else ["--no-web"]),
                 *([] if self.config.start_runner else ["--no-runner"]),
                 *(["--remote"] if self.config.start_remote else []),
                 *(["--remote-insecure"] if self.config.start_remote and self.config.remote_insecure_lan else [])],
                cwd=Path.cwd(), env=self.config.child_env(),
                stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        finally:
            fh.close()
        return self._detached.pid

    def wait_until_ready(self, timeout: float = 10.0) -> str | None:
        """After start_detached(): wait for the control socket. Returns None when ready, else an error message."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._detached is not None and self._detached.poll() is not None:
                return f"supervisor exited with code {self._detached.returncode}"
            if self.config.socket_path.exists():
                try:
                    from .protocol import request

                    if request(self.config.socket_path, "status").get("ok"):
                        return None
                except (OSError, RuntimeError, ValueError):
                    pass
            time.sleep(0.1)
        return f"control socket did not appear within {timeout:.0f}s"


def daemon_main(argv: list[str] | None = None) -> int:
    """Entry point for `python -m nai.service.daemon`."""
    import argparse

    parser = argparse.ArgumentParser(prog="nai-service", description="nai supervisor daemon")
    parser.add_argument("--state-dir", default=None, help="State directory (default NAI_STATE_DIR or .nai)")
    parser.add_argument("--host", default=None, help="Web bind address")
    parser.add_argument("--port", type=int, default=None, help="Web port")
    parser.add_argument("--no-web", action="store_true", help="Do not start the web interface")
    parser.add_argument("--no-runner", action="store_true", help="Do not start the runner")
    parser.add_argument("--foreground", action="store_true", help="Run in the foreground (default for this entry point)")
    add_remote_arguments(parser)
    args = parser.parse_args(argv)

    cfg = ServiceConfig.from_env(
        args.state_dir,
        web_host=args.host,
        web_port=args.port,
        start_web=False if args.no_web else None,
        start_runner=False if args.no_runner else None,
    )
    apply_remote_arguments(cfg, args)
    try:
        cfg.check_remote_bind()
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    daemon = ServiceDaemon(cfg)
    try:
        return daemon.run_forever()
    except ServiceAlreadyRunning as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3


def add_remote_arguments(parser: Any) -> None:
    """The opt-in worker API flags shared by `nai service start` and `python -m nai.service.daemon`."""
    parser.add_argument("--remote", action="store_true",
                        help="Also supervise the worker API (`nai remote serve`) on NAI_REMOTE_HOST:NAI_REMOTE_PORT "
                             "(default 127.0.0.1:8765; env NAI_SERVICE_REMOTE=1)")
    parser.add_argument("--remote-insecure", action="store_true",
                        help="Like --remote, and allow a non-loopback bind without TLS (--insecure-lan); trusted "
                             "networks only (env NAI_SERVICE_REMOTE_INSECURE=1)")


def apply_remote_arguments(cfg: ServiceConfig, args: Any) -> None:
    """Flags override the environment; --remote-insecure implies --remote."""
    if getattr(args, "remote", False) or getattr(args, "remote_insecure", False):
        cfg.start_remote = True
    if getattr(args, "remote_insecure", False):
        cfg.remote_insecure_lan = True


if __name__ == "__main__":
    raise SystemExit(daemon_main())
