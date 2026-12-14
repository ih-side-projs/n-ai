"""Managed subprocess wrapper used by the supervisor (thin wrapper, no reimplementation)."""
from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def tail_file(path: Path, lines: int = 100, *, block: int = 65536) -> str:
    """Return the last `lines` lines of a file without reading all of it (logs grow for weeks)."""
    lines = max(0, int(lines))
    if lines == 0:
        return ""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            pos = fh.tell()
            data = b""
            # One extra newline: the last line usually ends with "\n".
            while pos > 0 and data.count(b"\n") <= lines:
                step = min(block, pos)
                pos -= step
                fh.seek(pos)
                data = fh.read(step) + data
    except OSError:
        return ""
    text = data.decode("utf-8", errors="replace")
    return "".join(text.splitlines(keepends=True)[-lines:])


def rotate_log(path: Path, max_bytes: int, backups: int) -> bool:
    """Rotate `path` to `path.1` ... `path.N` when it is larger than max_bytes. Returns True if rotated."""
    if max_bytes <= 0:
        return False
    try:
        if path.stat().st_size <= max_bytes:
            return False
    except OSError:
        return False
    if backups <= 0:
        path.unlink(missing_ok=True)
        return True
    for i in range(backups - 1, 0, -1):
        src = path.with_name(f"{path.name}.{i}")
        if src.exists():
            os.replace(src, path.with_name(f"{path.name}.{i + 1}"))
    os.replace(path, path.with_name(f"{path.name}.1"))
    return True


@dataclass
class ManagedProcess:
    """One supervised child process with its own log file and lifecycle."""

    name: str
    command: list[str]
    cwd: Path
    env: dict[str, str]
    log_path: Path | None = None
    auto_restart: bool = True
    restart_limit: int = 3
    restart_backoff: float = 2.0
    stop_timeout: float = 15.0
    # A child that stays up this long gets a fresh crash budget.
    stable_seconds: float = 60.0
    log_max_bytes: int = 0
    log_backups: int = 3
    process: subprocess.Popen | None = field(default=None, repr=False)
    restarts: int = 0                  # consecutive crash restarts (the budget counter)
    total_restarts: int = 0            # every restart since the supervisor started
    started_at: str | None = None
    started_mono: float | None = None
    next_restart_at: float | None = None   # monotonic time of a scheduled crash restart
    last_exit: int | None = None
    last_error: str | None = None
    _log_handle: Any = field(default=None, repr=False)
    _retired: bool = False
    _stopped_explicitly: bool = False

    @property
    def pid(self) -> int | None:
        """Pid."""
        return self.process.pid if self.process else None

    @property
    def running(self) -> bool:
        """Running."""
        return self.process is not None and self.process.poll() is None

    @property
    def retired(self) -> bool:
        """True once the restart budget is exhausted (until a manual restart)."""
        return self._retired

    def start(self) -> None:
        """Start."""
        if self.running:
            return
        if self.log_path is None:
            raise ValueError(f"{self.name}: log_path is required")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._close_log()
        rotate_log(self.log_path, self.log_max_bytes, self.log_backups)
        self._log_handle = open(self.log_path, "ab", buffering=0)
        try:
            self.process = subprocess.Popen(
                self.command,
                cwd=str(self.cwd),
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=self._log_handle,
                stderr=subprocess.STDOUT,
                start_new_session=True,  # own process group so children get stopped too
            )
        except OSError as exc:
            self._close_log()
            self.last_error = f"start failed: {exc}"
            raise
        self.started_at = _now()
        self.started_mono = time.monotonic()
        self.next_restart_at = None
        self.last_error = None
        self._stopped_explicitly = False

    def poll(self) -> str:
        """Return 'running', 'stopped', 'crashed', or 'disabled'."""
        if self._retired:
            return "disabled"
        if self.process is None:
            return "stopped"
        rc = self.process.poll()
        if rc is None:
            return "running"
        self.last_exit = rc
        self._close_log()
        if self._stopped_explicitly or rc == 0:
            return "stopped"
        self.last_error = f"exited with code {rc}"
        return "crashed"

    def uptime(self) -> float:
        """Seconds since the current process was started (0 if not running)."""
        if not self.running or self.started_mono is None:
            return 0.0
        return time.monotonic() - self.started_mono

    def signal_stop(self) -> None:
        """Send SIGTERM to the process group without waiting (lets several children stop in parallel)."""
        self._stopped_explicitly = True
        self.next_restart_at = None
        proc = self.process
        if proc is None or proc.poll() is not None:
            return
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            try:
                proc.terminate()
            except OSError:
                pass

    def wait_stopped(self, timeout: float | None = None) -> bool:
        """Wait for exit after signal_stop(); SIGKILL the group when the timeout passes."""
        proc = self.process
        if proc is None:
            return True
        timeout = self.stop_timeout if timeout is None else timeout
        try:
            proc.wait(timeout=max(0.0, timeout))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError):
                proc.kill()
            proc.wait(timeout=5)
        self._close_log()
        self.last_exit = proc.returncode
        return True

    def stop(self, timeout: float | None = None) -> bool:
        """SIGTERM the process group, then SIGKILL if needed. Returns True if exited."""
        if not self.process:
            self._stopped_explicitly = True
            self.next_restart_at = None
            return True
        self.signal_stop()
        return self.wait_stopped(timeout)

    def restart(self) -> None:
        """Manual restart: also clears retirement and grants a fresh crash budget."""
        self.stop()
        self.process = None
        self.started_at = None
        self._retired = False
        self.restarts = 0
        self.next_restart_at = None
        self.start()

    def schedule_restart(self, now: float) -> float:
        """Count one crash restart and schedule it with linear backoff (capped at 10s). Returns the delay."""
        self.restarts += 1
        self.total_restarts += 1
        delay = min(self.restart_backoff * self.restarts, 10.0)
        self.next_restart_at = now + delay
        return delay

    def retire(self) -> None:
        """Permanently disable this process (e.g. after exceeding restart limit)."""
        self._retired = True
        self.next_restart_at = None

    def _close_log(self) -> None:
        if self._log_handle:
            try:
                self._log_handle.close()
            finally:
                self._log_handle = None

    def status(self) -> dict[str, Any]:
        """Status."""
        state = self.poll()
        if state == "crashed" and self.next_restart_at is not None:
            state = "restarting"
        return {
            "name": self.name,
            "pid": self.pid,
            "state": state,
            "command": self.command,
            "started_at": self.started_at,
            "last_exit": self.last_exit,
            "restarts": self.restarts,
            "total_restarts": self.total_restarts,
            "retired": self._retired,
            "log": str(self.log_path) if self.log_path else None,
            "last_error": self.last_error,
        }

    def tail_log(self, lines: int = 100) -> str:
        """Tail log."""
        if not self.log_path:
            return ""
        return tail_file(self.log_path, lines)
