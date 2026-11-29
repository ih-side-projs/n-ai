"""Constants and helpers shared by the store modules.

Verbatim from the former monolithic ``nai.store.store``, which re-exports every
name defined here so existing imports keep working.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from .. import layout, manifest, paths
from ..langs import registry as language_registry  # noqa: F401  (re-export)
from ..langs import support as language_support  # noqa: F401  (re-export)
from .errors import ExportImportError, StoreError
from .hashing import canonical_json

if TYPE_CHECKING:
    from .backup import _BundleReader

NODE_STATUSES = {
    "draft", "awaiting_approval", "approved", "ready", "running", "verifying",
    "done", "failed", "escalated", "blocked", "stale",
}
# Design-stage nodes are not built yet. Rehashing them must not invalidate them
# into `stale`, which would let the build planner promote them to `ready`.
HASH_DESIGN_STATUSES = {"draft", "awaiting_approval"}
PROJECT_STATUSES = {"active", "paused", "done", "cancelled", "archived"}
NODE_KINDS = {"system", "subsystem", "application", "component", "leaf", "integration"}
JOB_KINDS = {
    "intake", "clarify", "decompose", "select_map", "interfaces", "check_interfaces",
    "component_spec", "lint", "reconcile",
    "contract_stub", "author_tests", "implement", "verify", "integrate", "diagnose", "review",
}
ARTIFACT_KINDS = {"spec", "contract", "code", "test", "output-file", "report", "log"}
APPROVAL_STAGES = {"component-map", "interfaces", "component-spec", "escalation"}
COMMAND_ACTIONS = {
    "pause", "resume", "cancel_job", "cancel", "retry_node", "approve", "reject",
    "rerun_stage", "reorder", "archive", "unarchive", "answer_intake", "begin_design",
}

# STO-4. A transition to stale is permitted from every state, including done.
_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"awaiting_approval", "stale"},
    "awaiting_approval": {"approved", "stale"},
    "approved": {"ready", "stale"},
    "ready": {"running", "blocked", "stale"},
    "running": {"verifying", "failed", "blocked", "stale"},
    "verifying": {"done", "failed", "blocked", "stale"},
    "done": {"stale"},
    "failed": {"ready", "escalated", "stale"},
    "escalated": {"ready", "stale"},
    "blocked": {"failed", "ready", "stale"},
    "stale": {"draft", "ready"},
}


def utc_now() -> str:
    """UTC ISO-8601 timestamp with a Z suffix."""
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def new_id() -> str:
    """Short globally-unique identifier suitable for SQLite primary keys."""
    return uuid.uuid4().hex[:12]


def _json_list(raw: Any) -> list[Any]:
    """Parse a JSON array column, tolerating NULL and malformed values."""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return list(raw)
    try:
        value = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except ValueError:
        return []
    return list(value) if isinstance(value, (list, tuple)) else []


def _json_dict(raw: Any) -> dict[str, Any]:
    """Parse a JSON object column, tolerating NULL and malformed values."""
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    try:
        value = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except ValueError:
        return {}
    return dict(value) if isinstance(value, dict) else {}


def _norm_cap(value: Any) -> str:
    """Capabilities are compared case-insensitively and without padding."""
    return str(value).strip().lower()


def _parse_stamp(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _format_stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _iso_plus(seconds: float, now: str | None = None) -> str:
    """``now + seconds`` in the store's timestamp format."""
    return _format_stamp(_parse_stamp(now) + timedelta(seconds=float(seconds)))


def _iso_minus(seconds: float, now: str | None = None) -> str:
    """``now - seconds`` in the store's timestamp format."""
    return _format_stamp(_parse_stamp(now) - timedelta(seconds=float(seconds)))


def _json_object(value: Any, label: str) -> str:
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise TypeError(f"{label} must be a JSON object")
    return canonical_json(value)


def _validated_language(settings: dict[str, Any]) -> str:
    """Return a supported language id for ``settings['language']``.

    ``None`` means "use the historical default" (Python).  An empty string is an
    explicit *undecided* project: the spec model chooses a language per
    application (see ``nai.langs.registry.language_id_for``).  A list is rejected
    outright: N-AI builds exactly one language per application.
    """
    raw = settings.get("language")
    if raw is None:
        return language_registry.DEFAULT_LANGUAGE
    if isinstance(raw, str) and not raw.strip():
        return ""
    if not isinstance(raw, str):
        raise StoreError(
            "settings.language must be one language id (one language per application) "
            "or empty to let the model decide"
        )
    try:
        return language_support.require_supported(raw)
    except language_registry.UnknownLanguageError as exc:
        raise StoreError(str(exc)) from None


def _validated_import_settings(raw: Any) -> dict[str, Any]:
    """Validate a bundle's project settings before import.

    Bundles can carry any language string; importing one must not smuggle an
    unsupported language past ``create_project``'s check.
    """
    try:
        settings = json.loads(raw) if isinstance(raw, str) and raw else {}
    except ValueError as exc:
        raise ExportImportError(f"invalid project settings in bundle: {exc}") from None
    if not isinstance(settings, dict):
        raise ExportImportError("invalid project settings in bundle: expected an object")
    try:
        settings["language"] = _validated_language(settings)
    except StoreError as exc:
        raise ExportImportError(str(exc)) from None
    return settings


def _decode_json(row: dict[str, Any], source: str, target: str) -> None:
    raw = row.pop(source, "{}")
    row[target] = json.loads(raw) if raw else {}


def _safe_relative_path(value: str) -> Path:
    """Validate a relative POSIX-style workspace path."""
    p = PurePosixPath(value.replace("\\", "/"))
    if p.is_absolute() or not p.parts or any(part in ("", ".", "..") for part in p.parts):
        raise ExportImportError(f"unsafe artifact path: {value!r}")
    return Path(*p.parts)


def _safe_filename(value: str) -> str:
    name = Path(value).name
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return name or "artifact.bin"


def _tree_parts(relpath: str) -> tuple[str, ...] | None:
    """Return safe parts for a project-tree file, or ``None`` for state/unsafe paths."""
    try:
        parts = _safe_relative_path(relpath).parts
    except ExportImportError:
        return None
    if not parts or parts[0] in {".nai", ".git"}:
        return None
    if parts[0] in {layout.MARKER_NAME, layout.MANIFEST_NAME}:
        return None
    return parts


def _contract_object(raw: Any) -> dict[str, Any]:
    """Decode a stored contract JSON column into a plain object."""
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _node_paths(rows: list[dict[str, Any]], slugs: dict[str, str]) -> dict[str, str]:
    """Map node id -> slug path below the root, using the slugs assigned on import."""
    by_id = {row["id"]: row for row in rows}
    cache: dict[str, str] = {}

    def walk(node_id: str) -> str:
        if node_id in cache:
            return cache[node_id]
        row = by_id.get(node_id)
        if row is None:
            return ""
        parent = row.get("parent_id")
        slug = slugs.get(node_id) or layout.slugify(str(row.get("name") or ""))
        if not parent:
            cache[node_id] = ""
        else:
            cache[node_id] = layout.node_path([*walk(parent).split("/"), slug])
        return cache[node_id]

    for node_id in by_id:
        walk(node_id)
    return cache


def _restore_project_tree(
    workspace: Path,
    tables: dict[str, Any],
    id_maps: dict[str, dict[str, str]],
    node_slugs: dict[str, str],
    bundle_manifest: dict[str, Any],
    bundle: _BundleReader,
) -> None:
    """Rebuild the project tree from bundled files and the stored spec/contract rows."""
    entries: dict[str, dict[str, Any]] = {}
    for item in bundle_manifest.get("tree_files") or []:
        if not isinstance(item, dict):
            continue
        relpath = str(item.get("path") or "")
        parts = _tree_parts(relpath)
        if parts is None:
            continue
        data = bundle.read("tree/" + relpath)
        expected = str(item.get("sha256") or "")
        if expected and hashlib.sha256(data).hexdigest() != expected:
            raise ExportImportError(f"tree file hash mismatch: {relpath}")
        target = paths.resolve_relative(workspace, relpath)
        paths.write_atomic(target, data, root=workspace)
        entries[relpath] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "node_id": id_maps["nodes"].get(item.get("node_id")),
            "stage": item.get("stage"),
        }

    paths_by_id = _node_paths(list(tables.get("nodes") or []), node_slugs)
    for row in tables.get("nodes") or []:
        node_id = row["id"]
        path = paths_by_id.get(node_id, "")
        spec_text = str(row.get("spec_text") or "")
        if spec_text:
            target = layout.spec_path(workspace, path)
            paths.write_atomic(target, spec_text, root=workspace)
            entries[layout.relative_to_root(workspace, target)] = {
                "sha256": manifest.sha256_text(spec_text),
                "node_id": id_maps["nodes"].get(node_id),
                "stage": "spec",
            }
        contract = _contract_object(row.get("contract_json"))
        if contract:
            text = json.dumps(contract, indent=2, sort_keys=True)
            targets = [layout.node_dir(workspace, path) / "interfaces.json"]
            if not row.get("parent_id"):
                targets.append(layout.contract_path(workspace))
            for target in targets:
                paths.write_atomic(target, text, root=workspace)
                entries[layout.relative_to_root(workspace, target)] = {
                    "sha256": manifest.sha256_text(text),
                    "node_id": id_maps["nodes"].get(node_id),
                    "stage": "contract",
                }

    manifest.write(workspace, entries)
