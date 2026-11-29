"""SQLite-backed persistence for N-AI (SS-STORE).

The API is intentionally independent of the core library (SS-CORE) and uses only
Python's standard library.

The implementation is split across sibling modules (``_base``, ``projects``,
``jobs``, ``artifacts``, ``workers``, ``backup`` and the shared ``_common``).
This module keeps the historical import surface: ``Store`` and every module-level
name formerly defined here are re-exported.
"""
# ruff: noqa: I001  (the alias one-per-line blocks below are deliberate re-exports)
from __future__ import annotations

import contextlib as contextlib
import hashlib as hashlib
import hmac as hmac
import json as json
import re as re
import shutil as shutil
import sqlite3 as sqlite3
import tempfile as tempfile
import threading as threading
import uuid as uuid
import zipfile as zipfile
from collections.abc import Iterator as Iterator
from collections.abc import Sequence as Sequence
from datetime import datetime as datetime
from datetime import timedelta as timedelta
from datetime import timezone as timezone
from pathlib import Path as Path
from pathlib import PurePosixPath as PurePosixPath
from typing import Any as Any

from .. import layout as layout
from .. import manifest as manifest
from .. import paths as paths
from ..langs import registry as language_registry  # noqa: F401  (re-export)
from ..langs import support as language_support  # noqa: F401  (re-export)

from ._base import StoreBase as StoreBase
from ._common import (
    _ALLOWED_TRANSITIONS as _ALLOWED_TRANSITIONS,
    _contract_object as _contract_object,
    _decode_json as _decode_json,
    _format_stamp as _format_stamp,
    _iso_minus as _iso_minus,
    _iso_plus as _iso_plus,
    _json_dict as _json_dict,
    _json_list as _json_list,
    _json_object as _json_object,
    _node_paths as _node_paths,
    _norm_cap as _norm_cap,
    _parse_stamp as _parse_stamp,
    _restore_project_tree as _restore_project_tree,
    _safe_filename as _safe_filename,
    _safe_relative_path as _safe_relative_path,
    _tree_parts as _tree_parts,
    _validated_import_settings as _validated_import_settings,
    _validated_language as _validated_language,
)
from ._common import (
    APPROVAL_STAGES as APPROVAL_STAGES,
    ARTIFACT_KINDS as ARTIFACT_KINDS,
    COMMAND_ACTIONS as COMMAND_ACTIONS,
    HASH_DESIGN_STATUSES as HASH_DESIGN_STATUSES,
    JOB_KINDS as JOB_KINDS,
    NODE_KINDS as NODE_KINDS,
    NODE_STATUSES as NODE_STATUSES,
    PROJECT_STATUSES as PROJECT_STATUSES,
)
from ._common import (
    canonical_json as canonical_json,
    new_id as new_id,
    utc_now as utc_now,
)
from .artifacts import ArtifactsMixin as ArtifactsMixin
from .backup import BackupMixin as BackupMixin
from .backup import _BundleReader as _BundleReader
from .errors import (
    DependencyCycleError as DependencyCycleError,
    DependencyError as DependencyError,
    ExportImportError as ExportImportError,
    InvalidTransition as InvalidTransition,
    StoreError as StoreError,
)
from .hashing import (
    content_hash as content_hash,
    sha1_text as sha1_text,
)
from .jobs import JobsMixin as JobsMixin
from .projects import ProjectsMixin as ProjectsMixin
from .workers import WorkersMixin as WorkersMixin


class Store(ProjectsMixin, JobsMixin, ArtifactsMixin, WorkersMixin, BackupMixin):
    """SQLite store with migrations, status transitions, hashes and project bundles.

    Args:
        db_path: SQLite database path.
        read_only: Open the main connection in SQLite read-only mode. The only
            write exception is :meth:`enqueue_command`, which opens a short-lived
            connection restricted to appending a control command. This supports
            STO-3's read-only web query connection and command inbox.
        backup_dir: Optional directory for daily database snapshots.
        backup_keep: Number of daily snapshots to retain (oldest removed first).
    """

# Keep ``StoreBase`` and the mixins out of this module's public surface: they are
# imported only to build ``Store`` and would otherwise look like store API.
del StoreBase, ProjectsMixin, JobsMixin, ArtifactsMixin, WorkersMixin, BackupMixin
