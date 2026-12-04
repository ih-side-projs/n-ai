"""Markdown helpers for unit docs: machine blocks, prose, requirements, links, summaries, hashes."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from .model import DocsError

#: ```nai-interface kind="python-api" target="..."  ... ```
_BLOCK_RE = re.compile(r"^```nai-interface(?P<attrs>[^\n]*)\n(?P<body>.*?)^```[ \t]*$", re.M | re.S)
_ATTR_RE = re.compile(r'\s*([a-z_]+)="([^"\n]*)"')
BLOCK_ATTRS = ("kind", "target")
BLOCK_KINDS = ("contract", "python-api", "http-routes", "cli", "sql-schema", "job-kinds", "json-schema")

_LINK_RE = re.compile(r"!?\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"\n]*\")?\)")
_REQ_ITEM_RE = re.compile(r"^\s*[-*]\s+\*\*([A-Za-z][A-Za-z0-9_-]{0,31})\*\*\s*(.*)$")


def estimate_tokens(text: str) -> int:
    """The project-wide estimate (chars/4, rounded up); same as nai.build.tenv.estimate_tokens."""
    return 0 if not text else max(1, (len(text) + 3) // 4)


@dataclass(frozen=True)
class MachineBlock:
    kind: str
    target: str
    body: str
    start: int          # offsets of the whole fenced block in the doc body
    end: int


def machine_blocks(body: str) -> list[MachineBlock]:
    """All ``nai-interface`` blocks, validated (known kinds and attributes only)."""
    blocks: list[MachineBlock] = []
    for m in _BLOCK_RE.finditer(body):
        attrs_text = m.group("attrs")
        attrs: dict[str, str] = {}
        pos = 0
        for am in _ATTR_RE.finditer(attrs_text):
            if attrs_text[pos:am.start()].strip():
                raise DocsError(f"malformed nai-interface attributes: {attrs_text.strip()!r}")
            attrs[am.group(1)] = am.group(2)
            pos = am.end()
        if attrs_text[pos:].strip():
            raise DocsError(f"malformed nai-interface attributes: {attrs_text.strip()!r}")
        unknown = sorted(set(attrs) - set(BLOCK_ATTRS))
        if unknown:
            raise DocsError(f"unknown nai-interface attributes: {', '.join(unknown)}")
        kind = attrs.get("kind", "")
        if kind not in BLOCK_KINDS:
            raise DocsError(f"unknown nai-interface kind {kind!r} (known: {', '.join(BLOCK_KINDS)})")
        blocks.append(MachineBlock(kind, attrs.get("target", ""), m.group("body"), m.start(), m.end()))
    return blocks


def replace_block_body(body: str, block: MachineBlock, new_content: str) -> str:
    """Return *body* with one block's content replaced (fence lines kept as written)."""
    header_end = body.index("\n", block.start) + 1
    content = new_content.rstrip("\n") + "\n" if new_content.strip() else ""
    return body[:header_end] + content + "```" + body[block.end:]


def prose(body: str) -> str:
    """The doc body minus its machine blocks (caps apply to this)."""
    return _BLOCK_RE.sub("", body).strip()


def prose_tokens(body: str) -> int:
    return estimate_tokens(prose(body))


def normalized_hash(body: str) -> str:
    """Approval/ack hash: whitespace-insensitive, frontmatter excluded (owner decision 4)."""
    canon = " ".join(body.split())
    return "sha256:" + hashlib.sha256(canon.encode("utf-8")).hexdigest()


def _section(body: str, title: str) -> str:
    out: list[str] = []
    inside = False
    for line in prose(body).splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower() == title.lower()
            continue
        if line.startswith("# "):
            inside = False
            continue
        if inside:
            out.append(line)
    return "\n".join(out)


def requirements(body: str) -> list[tuple[str, str]]:
    """``(id, text)`` pairs from the ``## Requirements`` section: ``- **ID** text`` items."""
    found: list[tuple[str, str]] = []
    for line in _section(body, "Requirements").splitlines():
        m = _REQ_ITEM_RE.match(line)
        if m:
            found.append((m.group(1), m.group(2).strip()))
    return found


def decision_ids(body: str) -> list[tuple[str, str]]:
    """``(id, text)`` for every ``- **ID** text`` item anywhere in a decisions doc."""
    found: list[tuple[str, str]] = []
    for line in prose(body).splitlines():
        m = _REQ_ITEM_RE.match(line)
        if m:
            found.append((m.group(1), m.group(2).strip()))
    return found


def links(body: str) -> list[str]:
    """Relative link targets (external URLs, mailto and in-page anchors are skipped)."""
    targets: list[str] = []
    for m in _LINK_RE.finditer(prose(body)):
        target = m.group(1)
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
            continue
        targets.append(target.split("#", 1)[0])
    return [t for t in targets if t]


def summary(body: str) -> str:
    """First sentence of the first prose paragraph (headings and list items skipped)."""
    para: list[str] = []
    for line in prose(body).splitlines():
        stripped = line.strip()
        if not stripped:
            if para:
                break
            continue
        if stripped.startswith(("#", "-", "*", "|", ">", "```", "<!--")):
            if para:
                break
            continue
        para.append(stripped)
    text = " ".join(para)
    text = re.sub(r"[*_`]", "", text)
    m = re.search(r"(?<=[.!?])\s", text)
    return (text[:m.start()] if m else text).strip()
