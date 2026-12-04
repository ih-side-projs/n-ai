"""Unit-docs data model: levels, doc types, frontmatter schema, caps and the docs-root config.

Design: docs/design/unit-docs.md. A *unit* is one directory of a docs tree holding
``functional.md``, ``design.md``, ``interface.md`` and optionally ``decisions.md``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1
SUPPORTED_FORMAT_VERSIONS = frozenset({1})

LEVELS = ("project", "application", "component")
DOC_TYPES = ("functional", "design", "interface", "decisions")
REQUIRED_DOCS = ("functional", "design", "interface")
STATUSES = ("reviewed", "unreviewed", "unverified")
INTERFACE_SOURCES = ("contract", "code")
OVERRIDE_KEYS = ("language", "platform", "package_name")

CONFIG_FILE = "nai-docs.toml"
INDEX_FILE = "INDEX.md"
DEFAULT_ROOTS = ("docs/units", "specs")

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}(\.[a-z0-9][a-z0-9_-]{0,63}){0,15}$")

# Frontmatter limits (untrusted input, section 9.5).
MAX_FRONTMATTER_BYTES = 4096
MAX_LIST_ITEMS = 64
MAX_STRING_CHARS = 512

COMMON_KEYS = ("format_version", "id", "parent", "level", "doc", "status", "hashes")
DOC_KEYS: dict[str, tuple[str, ...]] = {
    "functional": ("title", "code_paths", "test_paths", "overrides"),
    "design": (),
    "interface": ("uses", "interface_source"),
    "decisions": (),
}
#: Canonical key order used when tooling rewrites frontmatter (ack).
KEY_ORDER = ("format_version", "id", "parent", "level", "doc", "status", "title", "code_paths", "test_paths",
             "uses", "interface_source", "overrides", "hashes")
HASH_KEYS = ("doc", "code")

# Prose caps in tokens (chars/4): (level, doc) -> cap. Section 4 of the design.
DEFAULT_CAPS: dict[tuple[str, str], int] = {
    ("project", "functional"): 600, ("application", "functional"): 500, ("component", "functional"): 400,
    ("project", "design"): 600, ("application", "design"): 600, ("component", "design"): 600,
    ("project", "interface"): 600, ("application", "interface"): 500, ("component", "interface"): 400,
    ("project", "decisions"): 600, ("application", "decisions"): 600, ("component", "decisions"): 400,
}
MACHINE_BLOCK_WARN = 1500
MACHINE_BLOCK_MAX = 3000
INDEX_SUMMARY_MAX = 30
MAX_PACK_TOKENS = 8000

TODO_MARKER = "nai:todo"


class DocsError(ValueError):
    """A unit-docs problem that stops one operation (parse, resolve, extract)."""


@dataclass
class Doc:
    """One parsed doc file."""

    path: Path
    kind: str                        # functional | design | interface | decisions
    meta: dict[str, Any]
    body: str                        # text after the frontmatter
    raw: str                         # the whole file

    @property
    def status(self) -> str:
        return str(self.meta.get("status") or "reviewed")

    @property
    def hashes(self) -> dict[str, str]:
        return dict(self.meta.get("hashes") or {})


@dataclass
class Unit:
    """One unit of the tree: a directory with its docs."""

    id: str
    parent: str
    level: str
    dir: Path
    docs: dict[str, Doc] = field(default_factory=dict)
    children: list[str] = field(default_factory=list)

    @property
    def functional(self) -> Doc | None:
        return self.docs.get("functional")

    @property
    def interface(self) -> Doc | None:
        return self.docs.get("interface")

    @property
    def title(self) -> str:
        doc = self.functional
        return str(doc.meta.get("title") or self.id) if doc else self.id

    @property
    def code_paths(self) -> list[str]:
        doc = self.functional
        return list(doc.meta.get("code_paths") or []) if doc else []

    @property
    def test_paths(self) -> list[str]:
        doc = self.functional
        return list(doc.meta.get("test_paths") or []) if doc else []

    @property
    def uses(self) -> list[str]:
        doc = self.interface
        return list(doc.meta.get("uses") or []) if doc else []

    @property
    def overrides(self) -> dict[str, str]:
        doc = self.functional
        return dict(doc.meta.get("overrides") or {}) if doc else {}

    @property
    def flags(self) -> list[str]:
        """Status flags of any doc in the unit (unreviewed/unverified), sorted."""
        return sorted({d.status for d in self.docs.values() if d.status != "reviewed"})


@dataclass
class DocsConfig:
    """Optional ``<docs root>/nai-docs.toml``. Limits are configured, not hard-coded (X9)."""

    caps: dict[tuple[str, str], int] = field(default_factory=lambda: dict(DEFAULT_CAPS))
    machine_block_warn: int = MACHINE_BLOCK_WARN
    machine_block_max: int = MACHINE_BLOCK_MAX
    index_summary_max: int = INDEX_SUMMARY_MAX
    max_pack_tokens: int = MAX_PACK_TOKENS
    #: Requirement-ID prefixes, e.g. ["STO-", "X"]; an ID is a prefix followed by digits. Prefixes (not regexes)
    #: keep a repo-supplied config from injecting a pathological pattern.
    requirement_prefixes: list[str] = field(default_factory=list)
    #: Relative directories whose *.py files must only reference defined requirement IDs.
    requirement_references: list[str] = field(default_factory=list)

    def requirement_regex(self) -> re.Pattern[str] | None:
        if not self.requirement_prefixes:
            return None
        alts = "|".join(re.escape(p) for p in sorted(self.requirement_prefixes, key=lambda p: (-len(p), p)))
        return re.compile(rf"(?<![A-Za-z0-9_-])(?:{alts})\d+(?![A-Za-z0-9_])")

    @classmethod
    def load(cls, root: Path) -> DocsConfig:
        cfg = cls()
        path = root / CONFIG_FILE
        if not path.is_file():
            return cfg
        try:
            import tomllib
        except ModuleNotFoundError:  # Python 3.10
            import tomli as tomllib  # type: ignore[no-redef]
        raw = path.read_bytes()
        if len(raw) > 16384:
            raise DocsError(f"{CONFIG_FILE}: larger than 16 KiB")
        try:
            data = tomllib.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise DocsError(f"{CONFIG_FILE}: {exc}") from None
        known = {"format_version", "caps", "machine_block_warn", "machine_block_max", "index_summary_max",
                 "max_pack_tokens", "requirements"}
        unknown = sorted(set(data) - known)
        if unknown:
            raise DocsError(f"{CONFIG_FILE}: unknown keys: {', '.join(unknown)}")
        for key, value in (data.get("caps") or {}).items():
            level, _, doc = str(key).partition(".")
            if (level, doc) not in DEFAULT_CAPS or not isinstance(value, int) or value <= 0:
                raise DocsError(f"{CONFIG_FILE}: invalid cap {key!r} (use 'level.doc' = positive int)")
            cfg.caps[(level, doc)] = value
        for name in ("machine_block_warn", "machine_block_max", "index_summary_max", "max_pack_tokens"):
            if name in data:
                if not isinstance(data[name], int) or data[name] <= 0:
                    raise DocsError(f"{CONFIG_FILE}: {name} must be a positive int")
                setattr(cfg, name, data[name])
        req = data.get("requirements") or {}
        if set(req) - {"prefixes", "references"}:
            raise DocsError(f"{CONFIG_FILE}: [requirements] takes only prefixes and references")
        for name, attr in (("prefixes", "requirement_prefixes"), ("references", "requirement_references")):
            values = req.get(name, [])
            if not isinstance(values, list) or not all(isinstance(v, str) and 0 < len(v) <= 64 for v in values):
                raise DocsError(f"{CONFIG_FILE}: requirements.{name} must be a list of short strings")
            setattr(cfg, attr, list(values))
        for prefix in cfg.requirement_prefixes:
            if not re.fullmatch(r"[A-Z][A-Z0-9]*-?", prefix):
                raise DocsError(f"{CONFIG_FILE}: requirement prefix {prefix!r} must look like 'STO-' or 'X'")
        return cfg
