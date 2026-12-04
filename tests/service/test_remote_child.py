"""The opt-in worker API child (`nai remote serve`) under the service supervisor."""
from __future__ import annotations

import argparse
import sys

import pytest

from nai.service import cli as service_cli
from nai.service.config import ServiceConfig
from nai.service.daemon import ServiceDaemon, add_remote_arguments, apply_remote_arguments


def _flags(*argv: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    add_remote_arguments(parser)
    return parser.parse_args(list(argv))


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("NAI_SERVICE_REMOTE", "NAI_SERVICE_REMOTE_INSECURE", "NAI_REMOTE_HOST", "NAI_REMOTE_PORT"):
        monkeypatch.delenv(name, raising=False)


def test_remote_is_off_by_default(service_config):
    cfg = ServiceConfig.from_env(service_config.state_dir)
    assert cfg.start_remote is False
    assert "remote" not in ServiceDaemon(cfg).children
    assert ServiceDaemon(cfg).status()["remote_url"] is None


def test_remote_child_command(service_config):
    service_config.start_remote = True
    service_config.remote_port = 9876
    proc = ServiceDaemon(service_config).children["remote"]
    assert proc.command == [sys.executable, "-m", "nai", "remote", "serve",
                            "--db", str(service_config.effective_db_path),
                            "--host", "127.0.0.1", "--port", "9876"]
    assert proc.log_path == service_config.log_dir / "remote.log"
    status = ServiceDaemon(service_config).status()
    assert status["remote_url"] == "http://127.0.0.1:9876"
    assert status["remote_insecure_lan"] is False


def test_remote_insecure_implies_remote_and_passes_insecure_lan(service_config):
    apply_remote_arguments(service_config, _flags("--remote-insecure"))
    assert service_config.start_remote and service_config.remote_insecure_lan
    assert ServiceDaemon(service_config).children["remote"].command[-1] == "--insecure-lan"


def test_plain_remote_flag_is_not_insecure(service_config):
    apply_remote_arguments(service_config, _flags("--remote"))
    assert service_config.start_remote and not service_config.remote_insecure_lan
    assert "--insecure-lan" not in ServiceDaemon(service_config).children["remote"].command


def test_env_enables_remote(service_config, monkeypatch):
    monkeypatch.setenv("NAI_SERVICE_REMOTE_INSECURE", "1")
    monkeypatch.setenv("NAI_REMOTE_HOST", "100.64.0.7")
    monkeypatch.setenv("NAI_REMOTE_PORT", "8800")
    cfg = ServiceConfig.from_env(service_config.state_dir)
    assert (cfg.start_remote, cfg.remote_insecure_lan, cfg.remote_host, cfg.remote_port) == \
        (True, True, "100.64.0.7", 8800)


def test_non_loopback_bind_needs_insecure(service_config):
    service_config.start_remote = True
    service_config.remote_host = "0.0.0.0"
    with pytest.raises(ValueError, match="--remote-insecure"):
        service_config.check_remote_bind()
    service_config.remote_insecure_lan = True
    service_config.check_remote_bind()
    service_config.start_remote = False
    service_config.remote_insecure_lan = False
    service_config.check_remote_bind()        # disabled: nothing to check


def test_cli_start_rejects_insecure_bind_before_spawning(service_config, monkeypatch, capsys):
    monkeypatch.setenv("NAI_REMOTE_HOST", "0.0.0.0")
    spawned = []
    monkeypatch.setattr(ServiceDaemon, "start_detached", lambda self: spawned.append(self) or 1)
    rc = service_cli.service_main(["--state-dir", str(service_config.state_dir), "start", "--remote"])
    assert rc == 1
    assert "refusing to bind" in capsys.readouterr().err
    assert spawned == []


def test_cli_start_forwards_remote_flags(service_config, monkeypatch):
    seen = {}

    def fake_start(cfg):
        seen["cfg"] = cfg
        seen["children"] = sorted(ServiceDaemon(cfg).children)
        return 0

    monkeypatch.setattr(service_cli, "_start_detached", fake_start)
    assert service_cli.service_main(["--state-dir", str(service_config.state_dir), "start",
                                     "--no-web", "--no-runner", "--remote-insecure"]) == 0
    assert seen["cfg"].start_remote and seen["cfg"].remote_insecure_lan
    assert seen["children"] == ["remote"]


def test_cli_foreground_forwards_remote_flags(service_config, monkeypatch):
    captured = []
    monkeypatch.setattr(service_cli, "daemon_main", lambda argv: captured.append(argv) or 0)
    service_cli.service_main(["--state-dir", str(service_config.state_dir), "start", "--foreground", "--remote"])
    assert "--remote" in captured[0] and "--remote-insecure" not in captured[0]


def test_detached_daemon_receives_remote_flags(service_config, monkeypatch):
    calls = []

    class FakePopen:
        pid = 4242

        def __init__(self, argv, **kwargs):
            calls.append(argv)

    monkeypatch.setattr("nai.service.daemon.subprocess.Popen", FakePopen)
    apply_remote_arguments(service_config, _flags("--remote-insecure"))
    ServiceDaemon(service_config).start_detached()
    assert calls[0][-2:] == ["--remote", "--remote-insecure"]


def test_daemon_main_refuses_insecure_bind(service_config, monkeypatch, capsys):
    from nai.service.daemon import daemon_main

    monkeypatch.setenv("NAI_REMOTE_HOST", "192.168.1.5")
    assert daemon_main(["--state-dir", str(service_config.state_dir), "--remote"]) == 2
    assert "refusing to bind" in capsys.readouterr().err


def test_supervised_remote_child_serves_health(service_config):
    """Real child: the supervisor's argv must actually start the worker API against the store."""
    import socket
    import threading
    import time

    import httpx

    from nai.store import Store

    Store(service_config.effective_db_path).close()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    service_config.start_remote = True
    service_config.remote_port = port
    daemon = ServiceDaemon(service_config)
    thread = threading.Thread(target=daemon.run_forever, daemon=True)
    thread.start()
    try:
        deadline, body = time.monotonic() + 20, None
        while time.monotonic() < deadline and body is None:
            try:
                body = httpx.get(f"http://127.0.0.1:{port}/worker/v1/health", timeout=1).json()
            except httpx.HTTPError:
                time.sleep(0.2)
        assert body is not None, daemon.children["remote"].tail_log(30)
        assert daemon.children["remote"].poll() == "running"
    finally:
        daemon._stop.set()
        thread.join(timeout=20)
    assert not daemon.children["remote"].running
