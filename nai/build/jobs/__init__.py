"""SS-BUILD job handlers executed by the scheduler (SS-SCHED).

The handlers live in unit-sized modules and are re-exported here so
``nai.build.jobs`` keeps its historical surface.  The package object itself is
the monkeypatch seam: handlers resolve shared names (``_run_coder`` and the
routing helpers) through it at call time.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ... import layout, manifest, paths
from ...exec import PHASE_RUN, PHASE_SETUP, needs_shell, shell_argv
from ...langs import knowledge, selection
from ...langs.base import Outcome
from ...remote import routing as remote_routing
from ...remote.recipes import spec_for
from ...remote.snapshots import default_snapshot_dir
from ...remote.target import RemoteTarget
from ..context_pack import assemble_context_pack
from ..escalation import raise_change_request
from ..prompts import get_prompt
from ..structured import (
    AUTHOR_TESTS_SCHEMA,
    DIAGNOSE_SCHEMA,
    REVIEW_SCHEMA,
    StructuredOutputError,
    call_structured_json,
)
from ..tenv import (
    LintResult,
    TargetEnv,
    TargetEnvManager,
    detect_stale_api,
    parse_target_env,
)
from ..tools_bridge import build_tools_bundle
from ..traceability import check_traceability
from ._common import *  # noqa: F403 - re-export the historical private surface
from .author_tests import (
    _scenario_requirements_for_integration as _scenario_requirements_for_integration,
)
from .author_tests import handle_author_tests as handle_author_tests
from .coder import _run_coder as _run_coder
from .contract_stub import handle_contract_stub as handle_contract_stub
from .implement import handle_implement as handle_implement
from .integrate import handle_integrate as handle_integrate
from .remote import _argv_targets as _argv_targets
from .remote import _coder_command_policy as _coder_command_policy
from .remote import _remote_block as _remote_block
from .remote import _remote_target as _remote_target
from .remote import _snapshot_dir as _snapshot_dir
from .remote import _syntax_precheck as _syntax_precheck
from .review import handle_diagnose as handle_diagnose
from .review import handle_review as handle_review
from .verify import _run_final_acceptance as _run_final_acceptance
from .verify import handle_verify as handle_verify

_IMPORTED_NAMES = (
    Any,
    Path,
    AUTHOR_TESTS_SCHEMA,
    DIAGNOSE_SCHEMA,
    LintResult,
    Outcome,
    PHASE_RUN,
    PHASE_SETUP,
    REVIEW_SCHEMA,
    RemoteTarget,
    StructuredOutputError,
    TargetEnv,
    TargetEnvManager,
    assemble_context_pack,
    build_tools_bundle,
    call_structured_json,
    check_traceability,
    datetime,
    default_snapshot_dir,
    detect_stale_api,
    get_prompt,
    hashlib,
    json,
    knowledge,
    layout,
    manifest,
    needs_shell,
    os,
    parse_target_env,
    paths,
    raise_change_request,
    re,
    remote_routing,
    selection,
    shell_argv,
    shlex,
    spec_for,
    stat,
    timezone,
)
