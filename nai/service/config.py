"""Configuration for the nai service supervisor."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ServiceConfig:
    """Settings for the supervisor. Defaults keep everything inside .nai/."""

    state_dir: Path = Path(".nai")
    start_web: bool = True
    start_runner: bool = True
    web_host: str = "127.0.0.1"
    web_port: int = 8080
    # Opt-in worker API child (`nai remote serve`). Loopback by default; any other bind needs remote_insecure_lan.
    start_remote: bool = False
    remote_host: str = "127.0.0.1"
    remote_port: int = 8765
    remote_insecure_lan: bool = False
    db_path: Path | None = None
    runner_args: list[str] = field(default_factory=list)
    python: str | None = None
    auto_restart: bool = True
    restart_limit: int = 3
    restart_backoff: float = 2.0
    stop_timeout: float = 15.0
    poll_interval: float = 0.5
    stable_seconds: float = 60.0           # uptime after which a child's crash budget resets
    job_history: int = 50                  # finished submitted jobs kept for status/log queries
    log_max_bytes: int = 20 * 1024 * 1024  # rotate a child log at (re)start once it is larger than this
    log_backups: int = 3
    socket_name: str = "service.sock"
    pid_name: str = "service.pid"
    lock_name: str = "service.lock"
    children_name: str = "service.children.json"
    log_dir_name: str = "logs"

    @property
    def socket_path(self) -> Path:
        """Socket path."""
        return self.state_dir / self.socket_name

    @property
    def pid_path(self) -> Path:
        """Pid path."""
        return self.state_dir / self.pid_name

    @property
    def lock_path(self) -> Path:
        """Single-instance flock file."""
        return self.state_dir / self.lock_name

    @property
    def children_path(self) -> Path:
        """Record of live child pids, used to reap orphans after a supervisor crash."""
        return self.state_dir / self.children_name

    @property
    def log_dir(self) -> Path:
        """Log dir."""
        return self.state_dir / self.log_dir_name

    @property
    def effective_db_path(self) -> Path:
        """Effective db path."""
        return self.db_path or self.state_dir / "nai.sqlite3"

    @classmethod
    def from_env(cls, state_dir: str | Path | None = None, **overrides) -> ServiceConfig:
        """Build an instance from environment variables."""
        import sys

        def flag(name: str) -> bool:
            return os.environ.get(name, "").lower() in ("1", "true", "yes")

        root = Path(state_dir or os.environ.get("NAI_STATE_DIR", ".nai"))
        insecure = flag("NAI_SERVICE_REMOTE_INSECURE")
        cfg = cls(
            state_dir=root,
            db_path=Path(os.environ["NAI_DB_PATH"]) if os.environ.get("NAI_DB_PATH") else None,
            web_host=os.environ.get("NAI_WEB_HOST", "127.0.0.1"),
            web_port=int(os.environ.get("NAI_WEB_PORT", "8080")),
            python=os.environ.get("NAI_PYTHON") or sys.executable,
            auto_restart=not flag("NAI_SERVICE_NO_RESTART"),
            # --remote-insecure implies --remote; the env forms let systemd units and `restart` keep the setting.
            start_remote=flag("NAI_SERVICE_REMOTE") or insecure,
            remote_insecure_lan=insecure,
            remote_host=os.environ.get("NAI_REMOTE_HOST", "127.0.0.1"),
            remote_port=int(os.environ.get("NAI_REMOTE_PORT", "8765")),
        )
        for key, value in overrides.items():
            if hasattr(cfg, key) and value is not None:
                setattr(cfg, key, value)
        return cfg

    def check_remote_bind(self) -> None:
        """Refuse a non-loopback worker API bind unless insecure LAN mode was explicitly requested.

        Same rule as `nai remote serve` (which also accepts TLS files; the service does not pass any), checked
        up front so a bad bind fails `nai service start` instead of crash-looping the child into retirement."""
        if not self.start_remote:
            return
        from ..remote.server import check_bind

        try:
            check_bind(self.remote_host, insecure_lan=self.remote_insecure_lan)
        except ValueError as exc:
            raise ValueError(f"{exc} (use --remote-insecure for a trusted LAN only)") from None

    def child_env(self) -> dict[str, str]:
        """Build the environment for a child process."""
        env = dict(os.environ)
        env["NAI_DB_PATH"] = str(self.effective_db_path)
        env["NAI_WEB_HOST"] = self.web_host
        env["NAI_WEB_PORT"] = str(self.web_port)
        # SCH-9 writes runner.json into the runner's state dir (same as state_dir here)
        env.setdefault("NAI_RUNNER_STATUS_FILE", str(self.state_dir / "runner.json"))
        return env
