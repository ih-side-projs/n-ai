"""StoreBase: connection, transaction, migration/backfill and event core.

Verbatim from the former monolithic ``nai.store.store``.  The mixins in the
sibling modules subclass this, and the facade ``nai.store.store`` composes them.
"""
from __future__ import annotations

import contextlib
import re
import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import layout, manifest, paths
from ._common import _json_object, new_id, utc_now
from .errors import StoreError

if TYPE_CHECKING:
    from .store import Store


class StoreBase:
    if TYPE_CHECKING:
        # Implemented by the sibling mixins; declared here so mypy can resolve
        # the cross-mixin calls this module makes.
        def list_projects(self, *, status: str | None = None) -> list[dict[str, Any]]: ...
        def backup_if_due(self, *, today: str | None = None) -> Path | None: ...


    def __init__(
        self,
        db_path: str | Path,
        *,
        read_only: bool = False,
        backup_dir: str | Path | None = None,
        backup_keep: int = 7,
        migration_dir: str | Path | None = None,
        allow_thread_sharing: bool = False,
    ) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.read_only = bool(read_only)
        #: The worker API serves requests from a thread pool; it opens its own
        #: connection with this flag and serializes calls behind a lock.  Every
        #: other user keeps sqlite3's thread-affinity check on.
        self.allows_thread_sharing = bool(allow_thread_sharing)
        self.backup_dir = Path(backup_dir).expanduser().resolve() if backup_dir else None
        self.backup_keep = int(backup_keep)
        self._backup_lock = threading.RLock()
        self._backup_stop: threading.Event | None = None
        self._backup_thread: threading.Thread | None = None
        self.last_backup_error: str | None = None
        if self.backup_keep < 1:
            raise ValueError("backup_keep must be at least 1")
        if self.read_only and not self.db_path.is_file():
            raise FileNotFoundError(self.db_path)
        if not self.read_only:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)

        if self.read_only:
            uri = self.db_path.as_uri() + "?mode=ro"
            self.conn = sqlite3.connect(
                uri, uri=True, isolation_level=None, timeout=10,
                check_same_thread=not self.allows_thread_sharing,
            )
        else:
            self.conn = sqlite3.connect(
                self.db_path, isolation_level=None, timeout=10,
                check_same_thread=not self.allows_thread_sharing,
            )
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA busy_timeout = 10000")
        if self.read_only:
            self.conn.execute("PRAGMA query_only = ON")
        else:
            self.conn.execute("PRAGMA journal_mode = WAL")
            self.conn.execute("PRAGMA synchronous = NORMAL")
            self._migrate(Path(migration_dir) if migration_dir else Path(__file__).with_name("migrations"))
            if self.backup_dir:
                self.backup_if_due()
                self._start_backup_scheduler()

    # ------------------------------------------------------------------
    # Lifecycle, transactions, migrations
    # ------------------------------------------------------------------
    def close(self) -> None:
        if self._backup_stop is not None:
            self._backup_stop.set()
        if self._backup_thread is not None and self._backup_thread.is_alive():
            self._backup_thread.join(timeout=5)
        self.conn.close()

    def _start_backup_scheduler(self) -> None:
        """Keep daily backups automatic even when the runner stays open."""
        if self.read_only or not self.backup_dir or self._backup_thread is not None:
            return
        self._backup_stop = threading.Event()

        def run() -> None:
            # Check periodically rather than sleeping until midnight so a
            # transient backup error is retried without requiring a restart.
            while self._backup_stop is not None and not self._backup_stop.wait(60):
                try:
                    self.backup_if_due()
                    self.last_backup_error = None
                except Exception as exc:  # backup failure must not kill the runner
                    self.last_backup_error = f"{type(exc).__name__}: {exc}"

        self._backup_thread = threading.Thread(target=run, name="nai-daily-backup", daemon=True)
        self._backup_thread.start()

    def __enter__(self) -> Store:
        return self  # type: ignore[return-value]

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        if self.read_only:
            raise StoreError("store is read-only")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _migrate(self, migration_dir: Path) -> None:
        migration_dir = migration_dir.resolve()
        if not migration_dir.is_dir():
            raise StoreError(f"migration directory not found: {migration_dir}")
        files = sorted(migration_dir.glob("[0-9][0-9][0-9][0-9]_*.sql"))
        if not files:
            raise StoreError(f"no numbered SQL migrations in {migration_dir}")
        current_exists = self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
        ).fetchone()
        current = 0
        if current_exists:
            row = self.conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations").fetchone()
            current = int(row["v"])
        available = max(int(re.match(r"^(\d{4})_", path.name).group(1)) for path in files)
        if current > available:
            raise StoreError(f"database schema version {current} is newer than this package ({available})")
        expected = current + 1
        for path in files:
            match = re.match(r"^(\d{4})_", path.name)
            version = int(match.group(1)) if match else -1
            if version <= current:
                continue
            if version != expected:
                raise StoreError(f"migration gap: expected {expected:04d}, found {path.name}")
            script = path.read_text(encoding="utf-8")
            # A few migrations must rebuild a parent table. SQLite ignores
            # PRAGMA foreign_keys inside a transaction, so opt out before BEGIN
            # and restore enforcement afterwards.
            fk_off = "PRAGMA FOREIGN_KEYS=OFF" in script.upper()
            if fk_off:
                self.conn.execute("PRAGMA foreign_keys=OFF")
            try:
                self.conn.execute("BEGIN IMMEDIATE")
                self._execute_sql_script(script)
                self.conn.execute(
                    "INSERT INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
                    (version, path.name, utc_now()),
                )
            except Exception:
                if self.conn.in_transaction:
                    self.conn.rollback()
                raise
            else:
                self.conn.commit()
            finally:
                if fk_off:
                    self.conn.execute("PRAGMA foreign_keys=ON")
            current = version
            expected = current + 1
        if self.schema_version >= 6:
            self._backfill_layout()

    def _backfill_layout(self) -> None:
        """Deterministically fill slug/output_root columns for pre-0006 rows."""
        if self.read_only:
            return
        with self._transaction() as conn:
            projects = [dict(row) for row in conn.execute(
                "SELECT id, name, workspace_path, slug, output_root FROM projects ORDER BY created_at, id"
            ).fetchall()]
            used: dict[str, set[str]] = {}
            for project in projects:
                workspace = Path(project["workspace_path"]).expanduser().resolve()
                output_root = project.get("output_root") or str(workspace.parent)
                slug = project.get("slug")
                taken = used.setdefault(output_root, set())
                if not slug:
                    slug = layout.unique_slug(workspace.name or project["name"], taken)
                    conn.execute(
                        "UPDATE projects SET slug=?, output_root=? WHERE id=?",
                        (slug, output_root, project["id"]),
                    )
                else:
                    conn.execute(
                        "UPDATE projects SET output_root=? WHERE id=? AND output_root IS NULL",
                        (output_root, project["id"]),
                    )
                taken.add(str(slug))
                project["slug"], project["output_root"] = slug, output_root

            for project in projects:
                rows = [dict(row) for row in conn.execute(
                    "SELECT id, parent_id, name, slug FROM nodes WHERE project_id=? ORDER BY created_at, id",
                    (project["id"],),
                ).fetchall()]
                by_parent: dict[str | None, list[dict[str, Any]]] = {}
                for row in rows:
                    by_parent.setdefault(row.get("parent_id"), []).append(row)
                for siblings in by_parent.values():
                    taken: set[str] = set()
                    for row in siblings:
                        slug = row.get("slug") or layout.unique_slug(row["name"], taken)
                        if not row.get("slug"):
                            conn.execute("UPDATE nodes SET slug=? WHERE id=?", (slug, row["id"]))
                        taken.add(str(slug))
        # Best-effort marker/manifest creation for projects that predate the layout.
        for project in self.list_projects():
            workspace = Path(project["workspace_path"]).expanduser()
            if not workspace.is_dir():
                continue
            try:
                if paths.read_marker(workspace) is None:
                    paths.write_marker(
                        workspace, project_id=project["id"],
                        slug=str(project.get("slug") or layout.slugify(workspace.name)),
                        name=str(project.get("name") or ""),
                    )
                if not layout.manifest_path(workspace).is_file():
                    manifest.write(workspace, manifest.scan(workspace))
            except OSError:
                continue

    def _has_column(self, table: str, column: str) -> bool:
        return any(row["name"] == column for row in self.conn.execute(f"PRAGMA table_info({table})").fetchall())

    def _node_path_for(self, conn: sqlite3.Connection, node_id: str) -> str:
        """Slug path below the root (root -> ``""``)."""
        has_slug = self._has_column("nodes", "slug")
        select = "SELECT id, parent_id, name, slug FROM nodes WHERE id=?" if has_slug else (
            "SELECT id, parent_id, name, NULL AS slug FROM nodes WHERE id=?"
        )
        parts: list[str] = []
        row = conn.execute(select, (node_id,)).fetchone()
        while row is not None and row["parent_id"] is not None:
            parts.append(str(row["slug"] or layout.slugify(row["name"])))
            row = conn.execute(select, (row["parent_id"],)).fetchone()
        return layout.node_path(list(reversed(parts)))

    def _execute_sql_script(self, script: str) -> None:
        """Execute a migration without executescript's implicit transaction commit."""
        statement = ""
        for line in script.splitlines():
            statement += line + "\n"
            if sqlite3.complete_statement(statement):
                sql = statement.strip()
                statement = ""
                if sql:
                    self.conn.execute(sql)
        if statement.strip():
            raise StoreError("incomplete SQL statement at end of migration")

    @property
    def schema_version(self) -> int:
        row = self.conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations").fetchone()
        return int(row["v"])

    # ------------------------------------------------------------------
    # Events (append-only)
    # ------------------------------------------------------------------
    def _insert_event(
        self,
        conn: sqlite3.Connection,
        project_id: str,
        *,
        node_id: str | None = None,
        job_id: str | None = None,
        level: str = "info",
        event_type: str,
        message: str,
        data: dict[str, Any] | None = None,
        time: str | None = None,
        event_id: str | None = None,
    ) -> str:
        event_id = event_id or new_id()
        conn.execute(
            """INSERT INTO events(id, project_id, node_id, job_id, time, level, type, message, data_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (event_id, project_id, node_id, job_id, time or utc_now(), level, event_type,
             message, _json_object(data if data is not None else {}, "event data")),
        )
        return event_id

    def record_event(
        self,
        project_id: str,
        event_type: str,
        message: str,
        *,
        node_id: str | None = None,
        job_id: str | None = None,
        level: str = "info",
        data: dict[str, Any] | None = None,
    ) -> str:
        with self._transaction() as conn:
            return self._insert_event(conn, project_id, node_id=node_id, job_id=job_id,
                                      level=level, event_type=event_type, message=message, data=data)
