"""nai.docs: hierarchical unit docs (design: docs/design/unit-docs.md).

Each unit (project, application, component) has ``functional.md``, ``design.md``, ``interface.md`` and
optionally ``decisions.md`` in a spec tree that mirrors the node tree. ``nai docs`` checks them, generates
``INDEX.md``, assembles per-unit context packs under the loading rule, and keeps interface blocks in sync
with code.
"""
from __future__ import annotations

from .model import DocsConfig, DocsError, Unit
from .tree import DocTree, Finding, find_docs_root, load, repo_root_for

__all__ = ["DocTree", "DocsConfig", "DocsError", "Finding", "Unit", "find_docs_root", "load", "repo_root_for"]
