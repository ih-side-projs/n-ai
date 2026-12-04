"""TOML frontmatter between ``+++`` lines: strict parsing (untrusted input) and deterministic writing."""
from __future__ import annotations

import json
from typing import Any

from .model import (
    COMMON_KEYS,
    DOC_KEYS,
    DOC_TYPES,
    HASH_KEYS,
    INTERFACE_SOURCES,
    KEY_ORDER,
    LEVELS,
    MAX_FRONTMATTER_BYTES,
    MAX_LIST_ITEMS,
    MAX_STRING_CHARS,
    OVERRIDE_KEYS,
    STATUSES,
    SUPPORTED_FORMAT_VERSIONS,
    DocsError,
)

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

FENCE = "+++"


def split(text: str) -> tuple[str, str]:
    """Return (frontmatter TOML, body). The file must start with a ``+++`` line."""
    if text.startswith("﻿"):
        text = text[1:]
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != FENCE:
        raise DocsError("missing frontmatter: the file must start with a '+++' line")
    size = 0
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r") == FENCE:
            fm = "\n".join(lines[1:i])
            if len(fm.encode("utf-8")) > MAX_FRONTMATTER_BYTES:
                raise DocsError(f"frontmatter larger than {MAX_FRONTMATTER_BYTES} bytes")
            return fm, "\n".join(lines[i + 1:])
        size += len(lines[i]) + 1
        if size > MAX_FRONTMATTER_BYTES:
            raise DocsError(f"frontmatter larger than {MAX_FRONTMATTER_BYTES} bytes")
    raise DocsError("unterminated frontmatter: no closing '+++' line")


def _string(key: str, value: Any) -> str:
    if not isinstance(value, str):
        raise DocsError(f"{key} must be a string")
    if len(value) > MAX_STRING_CHARS:
        raise DocsError(f"{key} is longer than {MAX_STRING_CHARS} characters")
    return value


def _string_list(key: str, value: Any) -> list[str]:
    if not isinstance(value, list):
        raise DocsError(f"{key} must be a list of strings")
    if len(value) > MAX_LIST_ITEMS:
        raise DocsError(f"{key} has more than {MAX_LIST_ITEMS} items")
    return [_string(f"{key}[]", v) for v in value]


def _string_table(key: str, value: Any, allowed: tuple[str, ...]) -> dict[str, str]:
    if not isinstance(value, dict):
        raise DocsError(f"{key} must be a table")
    unknown = sorted(set(value) - set(allowed))
    if unknown:
        raise DocsError(f"{key}: unknown keys {', '.join(unknown)} (allowed: {', '.join(allowed)})")
    return {k: _string(f"{key}.{k}", v) for k, v in value.items()}


def parse(text: str, *, expected_doc: str | None = None) -> tuple[dict[str, Any], str]:
    """Parse and validate a doc's frontmatter. Returns (meta, body). Unknown keys are errors."""
    fm, body = split(text)
    try:
        data = tomllib.loads(fm)
    except ValueError as exc:
        raise DocsError(f"invalid TOML frontmatter: {exc}") from None
    doc = data.get("doc")
    if doc not in DOC_TYPES:
        raise DocsError(f"doc must be one of {', '.join(DOC_TYPES)}")
    if expected_doc is not None and doc != expected_doc:
        raise DocsError(f"doc = {doc!r} does not match the file name ({expected_doc}.md)")
    allowed = set(COMMON_KEYS) | set(DOC_KEYS[doc])
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise DocsError(f"unknown frontmatter keys for a {doc} doc: {', '.join(unknown)}")
    for key in ("format_version", "id", "parent", "level", "doc"):
        if key not in data:
            raise DocsError(f"missing frontmatter key: {key}")
    meta: dict[str, Any] = {}
    version = data["format_version"]
    if not isinstance(version, int) or isinstance(version, bool) or version not in SUPPORTED_FORMAT_VERSIONS:
        raise DocsError(f"unsupported format_version {version!r} (supported: {sorted(SUPPORTED_FORMAT_VERSIONS)})")
    meta["format_version"] = version
    for key in ("id", "parent", "level", "doc"):
        meta[key] = _string(key, data[key])
    if meta["level"] not in LEVELS:
        raise DocsError(f"level must be one of {', '.join(LEVELS)}")
    meta["status"] = _string("status", data.get("status", "reviewed"))
    if meta["status"] not in STATUSES:
        raise DocsError(f"status must be one of {', '.join(STATUSES)}")
    if "hashes" in data:
        meta["hashes"] = _string_table("hashes", data["hashes"], HASH_KEYS)
    if doc == "functional":
        if "title" not in data:
            raise DocsError("functional docs need a title")
        meta["title"] = _string("title", data["title"])
        for key in ("code_paths", "test_paths"):
            meta[key] = _string_list(key, data.get(key, []))
        if "overrides" in data:
            meta["overrides"] = _string_table("overrides", data["overrides"], OVERRIDE_KEYS)
    if doc == "interface":
        meta["uses"] = _string_list("uses", data.get("uses", []))
        meta["interface_source"] = _string("interface_source", data.get("interface_source", "code"))
        if meta["interface_source"] not in INTERFACE_SOURCES:
            raise DocsError(f"interface_source must be one of {', '.join(INTERFACE_SOURCES)}")
    return meta, body


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)  # a valid TOML basic string
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_toml_value(value[k])}" for k in sorted(value)) + " }" if value else "{}"
    raise DocsError(f"cannot write {type(value).__name__} to frontmatter")


def render(meta: dict[str, Any]) -> str:
    """Deterministic frontmatter (canonical key order), including the ``+++`` fences."""
    lines = [FENCE]
    for key in KEY_ORDER:
        if key in meta and meta[key] is not None:
            value = meta[key]
            if key in ("test_paths", "uses", "hashes", "overrides") and not value:
                continue  # optional and empty: omit (code_paths is always written, even empty)
            lines.append(f"{key} = {_toml_value(value)}")
    lines.append(FENCE)
    return "\n".join(lines) + "\n"
