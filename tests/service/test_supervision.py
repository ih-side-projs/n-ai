"""Supervision behaviour of the service daemon: restart scheduling, crash budgets, shutdown, orphans, logs.

Everything uses short-lived fake child processes; no model, web server or runner is started.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from nai.service.cli import service_main
from nai.service.daemon import ServiceDaemon
from nai.service.process import rotate_log, tail_file

SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]
CRASHER = [sys.executable, "-c", "import sys; sys.exit(3)"]
# Exits 0.5s after SIGTERM, so sequential stopping is measurably slower than parallel stopping.
SLOW_STOPPER = [sys.executable, "-c",
                "import signal, sys, time\n"
                "signal.signal(signal.SIGTERM, lambda *a: (time.sleep(0.5), sys.exit(0)))\n"
                "print('ready', flush=True)\n"
                "time.sleep(60)\n"]


def _wait(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


@pytest.fixture
def daemon(service_config):
    service_config.auto_restart = True
    service_config.restart_limit = 2
    service_config.restart_backoff = 5.0
    d = ServiceDaemon(service_config)
    yield d
    d.shutdown_children()


def _add(d: ServiceDaemon, name: str, command: list[str]) -> None:
    d.children[name] = d._process(name, command, auto_restart=True)


class TestRestartScheduling:
    def test_crash_restart_is_scheduled_not_slept(self, daemon):
        _add(daemon, "crashy", CRASHER)
        _add(daemon, "steady", SLEEPER)
        for proc in daemon.children.values():
            proc.start()
        crashy, steady = daemon.children["crashy"], daemon.children["steady"]
        assert _wait(lambda: not crashy.running)

        now = time.monotonic()
        t0 = time.monotonic()
        daemon._watch_children(now)
        assert time.monotonic() - t0 < 1.0, "watch pass must not sleep for the backoff"
        assert crashy.status()["state"] == "restarting"
        assert crashy.restarts == 1
        assert steady.poll() == "running"

        daemon._watch_children(now + 1.0)       # backoff not over yet
        assert crashy.process.poll() is not None
        daemon._watch_children(now + 5.1)       # backoff over: started again
        assert crashy.started_mono is not None and crashy.next_restart_at is None

    def test_budget_exhaustion_retires(self, daemon):
        _add(daemon, "crashy", CRASHER)
        proc = daemon.children["crashy"]
        proc.start()
        now = time.monotonic()
        for _ in range(proc.restart_limit + 1):
            assert _wait(lambda: not proc.running)
            daemon._watch_children(now)
            now += 11.0
            daemon._watch_children(now)         # performs the scheduled start (if any)
        assert _wait(lambda: proc.poll() in ("disabled", "crashed"))
        daemon._watch_children(now)
        assert proc.retired
        assert proc.status()["state"] == "disabled"

    def test_stable_child_gets_fresh_budget(self, daemon):
        _add(daemon, "steady", SLEEPER)
        proc = daemon.children["steady"]
        proc.stable_seconds = 0.0
        proc.start()
        proc.restarts = 2
        daemon._watch_children()
        assert proc.restarts == 0

    def test_manual_restart_unretires(self, daemon):
        _add(daemon, "steady", SLEEPER)
        proc = daemon.children["steady"]
        proc.retire()
        proc.restarts = proc.restart_limit
        daemon.dispatch("restart", {"name": "steady"})
        assert proc.running
        assert not proc.retired
        assert proc.restarts == 0
        assert proc.status()["state"] == "running"

    def test_restart_without_name_restarts_all_children(self, daemon):
        _add(daemon, "a", SLEEPER)
        _add(daemon, "b", SLEEPER)
        for proc in daemon.children.values():
            proc.start()
        before = {n: p.pid for n, p in daemon.children.items()}
        for name in (None, ""):
            data = daemon.dispatch("restart", {"name": name})
            assert data == {"restarted": ["a", "b"]}
            after = {n: p.pid for n, p in daemon.children.items()}
            assert all(daemon.children[n].running for n in after)
            assert all(after[n] != before[n] for n in after)
            before = after


class TestShutdown:
    def test_children_stop_in_parallel(self, daemon):
        daemon.config.stop_timeout = 5.0
        for name in ("a", "b", "c"):
            _add(daemon, name, SLOW_STOPPER)
            daemon.children[name].stop_timeout = 5.0
            daemon.children[name].start()
        assert _wait(lambda: all("ready" in p.tail_log() for p in daemon.children.values()))
        t0 = time.monotonic()
        daemon.shutdown_children()
        elapsed = time.monotonic() - t0
        assert all(not p.running for p in daemon.children.values())
        assert elapsed < 1.3, f"sequential stop would take ~1.5s, took {elapsed:.2f}s"

    def test_sighup_reload_restarts_children(self, daemon):
        _add(daemon, "a", SLEEPER)
        thread = threading.Thread(target=daemon.run_forever, daemon=True)
        thread.start()
        try:
            proc = daemon.children["a"]
            assert _wait(lambda: proc.running)
            first = proc.pid
            daemon._reload.set()            # what the SIGHUP handler does
            assert _wait(lambda: proc.running and proc.pid != first)
        finally:
            daemon._stop.set()
            thread.join(timeout=10)
        assert not daemon.children["a"].running
        assert not daemon.config.children_path.exists()


class TestJobs:
    def test_finished_jobs_are_pruned(self, daemon):
        daemon.config.job_history = 2
        for i in range(4):
            daemon.spawn_job(["--help"], name=f"j{i}")
        assert _wait(lambda: all(not p.running for p in daemon.jobs.values()), timeout=30)
        daemon._watch_children()
        assert sorted(daemon.jobs) == ["j2", "j3"]

    def test_job_id_cannot_shadow_child(self, daemon):
        _add(daemon, "runner", SLEEPER)
        with pytest.raises(ValueError, match="clashes"):
            daemon.spawn_job(["--help"], name="runner")

    def test_cancel_reports_whether_it_was_running(self, daemon):
        job = daemon.jobs["j"] = daemon._process("j", SLEEPER, auto_restart=False)
        job.start()
        assert daemon.dispatch("cancel", {"id": "j"}) == {"cancelled": True, "state": "stopped"}
        assert daemon.dispatch("cancel", {"id": "j"})["cancelled"] is False


class TestOrphans:
    def _spawn(self) -> subprocess.Popen:
        return subprocess.Popen(SLEEPER, start_new_session=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def test_recorded_orphan_is_reaped(self, daemon):
        orphan = self._spawn()
        try:
            daemon.config.children_path.write_text(json.dumps([{"name": "runner", "pid": orphan.pid, "argv": SLEEPER}]))
            assert daemon.reap_orphans() == [orphan.pid]
            assert orphan.wait(timeout=5) is not None
            assert not daemon.config.children_path.exists()
        finally:
            if orphan.poll() is None:
                orphan.kill()

    def test_pid_with_different_command_is_left_alone(self, daemon):
        bystander = self._spawn()
        try:
            daemon.config.children_path.write_text(json.dumps(
                [{"name": "runner", "pid": bystander.pid, "argv": [sys.executable, "-m", "nai", "run"]}]))
            assert daemon.reap_orphans() == []
            assert bystander.poll() is None
        finally:
            bystander.kill()
            bystander.wait()

    def test_live_children_are_recorded(self, daemon):
        _add(daemon, "a", SLEEPER)
        daemon.children["a"].start()
        daemon._watch_children()
        records = json.loads(daemon.config.children_path.read_text())
        assert records == [{"name": "a", "pid": daemon.children["a"].pid, "argv": SLEEPER}]


class TestLogs:
    def test_tail_file_reads_only_the_end(self, tmp_path: Path):
        path = tmp_path / "x.log"
        path.write_text("".join(f"line {i}\n" for i in range(20000)))
        assert tail_file(path, 3, block=64) == "line 19997\nline 19998\nline 19999\n"
        assert tail_file(path, 0) == ""
        assert tail_file(tmp_path / "missing.log", 5) == ""
        path.write_text("a\nb")                   # no trailing newline
        assert tail_file(path, 1) == "b"
        assert tail_file(path, 10) == "a\nb"

    def test_rotate_log(self, tmp_path: Path):
        path = tmp_path / "web.log"
        for content in ("first-" * 10, "second" * 10, "third-" * 10):
            path.write_text(content)
            assert rotate_log(path, max_bytes=10, backups=2)
        assert not path.exists()
        assert (tmp_path / "web.log.1").read_text().startswith("third")
        assert (tmp_path / "web.log.2").read_text().startswith("second")
        assert not (tmp_path / "web.log.3").exists()
        path.write_text("small")
        assert not rotate_log(path, max_bytes=10, backups=2)

    def test_child_log_rotates_on_start(self, daemon):
        daemon.config.log_dir.mkdir(parents=True, exist_ok=True)
        (daemon.config.log_dir / "a.log").write_bytes(b"x" * 100)
        _add(daemon, "a", SLEEPER)
        daemon.children["a"].log_max_bytes = 10
        daemon.children["a"].start()
        assert (daemon.config.log_dir / "a.log.1").stat().st_size == 100


class TestCLI:
    def test_status_with_stale_socket(self, service_config, capsys):
        service_config.state_dir.mkdir(parents=True, exist_ok=True)
        service_config.socket_path.write_text("")  # not a listening socket: connect is refused
        rc = service_main(["--state-dir", str(service_config.state_dir), "status"])
        assert rc == 0
        assert "stale socket" in capsys.readouterr().out

    def test_start_refused_while_lock_held(self, service_config):
        from nai.service.daemon import ServiceAlreadyRunning

        holder = ServiceDaemon(service_config)
        holder.acquire_lock()                       # a live supervisor, even with no socket or pid file
        service_config.pid_path.unlink()
        try:
            with pytest.raises(ServiceAlreadyRunning):
                ServiceDaemon(service_config).start_detached()
        finally:
            holder.release_lock()

    def test_detached_start_and_stop_round_trip(self, service_config, capsys, monkeypatch):
        state = str(service_config.state_dir)
        monkeypatch.setenv("NAI_SERVICE_NO_RESTART", "1")
        rc = service_main(["--state-dir", state, "start", "--no-web", "--no-runner"])
        out = capsys.readouterr()
        assert rc == 0, out.err
        assert "Service started" in out.out
        try:
            assert service_main(["--state-dir", state, "status", "--json"]) == 0
            data = json.loads(capsys.readouterr().out)
            assert data["running"] is True and data["children"] == {}
            assert "supervisor started" in (service_config.log_dir / "service.log").read_text()
        finally:
            assert service_main(["--state-dir", state, "stop"]) == 0
        assert "Service stopped" in capsys.readouterr().out
        assert not service_config.socket_path.exists()
        assert not service_config.pid_path.exists()
        assert "supervisor stopped" in (service_config.log_dir / "service.log").read_text()
