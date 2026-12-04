"""Frontmatter parsing and deterministic rendering (design section 3.2 and 9.5)."""
from __future__ import annotations

import pytest

from nai.docs import frontmatter
from nai.docs.model import MAX_FRONTMATTER_BYTES, DocsError


def _fm(**keys: object) -> str:
    """Build a frontmatter block from Python-ish values (strs, ints, lists)."""
    lines = ["+++"]
    for key, value in keys.items():
        if isinstance(value, str):
            lines.append(f"{key} = {value!r}".replace("'", '"'))
        elif isinstance(value, bool):
            lines.append(f"{key} = {'true' if value else 'false'}")
        elif isinstance(value, list):
            rendered = ", ".join(f'"{v}"' if isinstance(v, str) else str(v) for v in value)
            lines.append(f"{key} = [{rendered}]")
        elif isinstance(value, dict):
            rendered = ", ".join(f'{k} = "{v}"' for k, v in value.items())
            lines.append(f"{key} = {{ {rendered} }}")
        else:
            lines.append(f"{key} = {value}")
    lines.append("+++")
    return "\n".join(lines) + "\nbody text\n"


BASE = {
    "format_version": 1,
    "id": "nai.store",
    "parent": "nai",
    "level": "component",
    "doc": "design",
    "status": "reviewed",
}


def test_parse_valid_docs_of_every_type() -> None:
    meta, body = frontmatter.parse(_fm(**BASE), expected_doc="design")
    assert (meta["format_version"], meta["id"], meta["parent"], meta["level"], meta["doc"], meta["status"]) == \
        (1, "nai.store", "nai", "component", "design", "reviewed")
    assert body == "body text\n"
    functional, _ = frontmatter.parse(
        _fm(**{**BASE, "doc": "functional", "title": "Store", "code_paths": ["a.py"], "test_paths": ["t.py"]}),
        expected_doc="functional",
    )
    assert (functional["title"], functional["code_paths"], functional["test_paths"]) == ("Store", ["a.py"], ["t.py"])
    interface, _ = frontmatter.parse(
        _fm(**{**BASE, "doc": "interface", "uses": ["nai.other"], "interface_source": "contract"}),
        expected_doc="interface",
    )
    assert (interface["uses"], interface["interface_source"]) == (["nai.other"], "contract")
    decisions, _ = frontmatter.parse(_fm(**{**BASE, "doc": "decisions"}), expected_doc="decisions")
    assert decisions["doc"] == "decisions"


def test_parse_defaults() -> None:
    functional, _ = frontmatter.parse(_fm(**{**BASE, "doc": "functional", "title": "T"}), expected_doc="functional")
    assert functional["code_paths"] == [] and functional["test_paths"] == [] and "overrides" not in functional
    interface, _ = frontmatter.parse(_fm(**{**BASE, "doc": "interface"}), expected_doc="interface")
    assert interface["uses"] == [] and interface["interface_source"] == "code"
    no_status, _ = frontmatter.parse(_fm(**{k: v for k, v in BASE.items() if k != "status"}))
    assert no_status["status"] == "reviewed"


FENCE_CASES = [
    pytest.param("format_version = 1\n+++\nbody", "must start with", id="missing-open"),
    pytest.param("+++\nformat_version = 1\nid = \"a\"\nbody without fence\n", "unterminated", id="missing-close"),
    pytest.param("+++\n" + "\n".join(f"# filler {i}" for i in range(5000)), "larger than", id="huge-unterminated"),
    pytest.param("+++\n" + "\n".join(f"# {i:0>80}" for i in range(100)) + "\n+++\nbody", "larger than",
                 id="oversized-with-fence"),
]


@pytest.mark.parametrize(("text", "match"), FENCE_CASES)
def test_bad_fences_and_oversize_rejected(text: str, match: str) -> None:
    # An unterminated block with many lines must fail fast (size cap), not scan forever.
    with pytest.raises(DocsError, match=match):
        frontmatter.parse(text)


def test_frontmatter_exactly_at_limit_accepted() -> None:
    # Build a frontmatter block just under the cap and confirm it is not rejected for size.
    head = 'format_version = 1\nid = "a"\nparent = ""\nlevel = "project"\ndoc = "design"\n'
    pad = MAX_FRONTMATTER_BYTES - len(head.encode("utf-8")) - 5
    text = "+++\n" + head + "#" * pad + "\n+++\n"
    assert len(frontmatter.split(text)[0].encode("utf-8")) <= MAX_FRONTMATTER_BYTES
    meta, _ = frontmatter.parse(text, expected_doc="design")
    assert meta["doc"] == "design"


def test_unknown_and_missing_keys_rejected() -> None:
    with pytest.raises(DocsError, match="unknown frontmatter keys"):
        frontmatter.parse(_fm(**{**BASE, "bogus": "x"}))
    # `title` belongs to functional docs only.
    with pytest.raises(DocsError, match="unknown frontmatter keys"):
        frontmatter.parse(_fm(**{**BASE, "title": "x"}))
    text = _fm(**{k: v for k, v in BASE.items() if k != "id"})
    with pytest.raises(DocsError, match="missing frontmatter key: id"):
        frontmatter.parse(text)


def test_doc_type_validated() -> None:
    with pytest.raises(DocsError, match="does not match the file name"):
        frontmatter.parse(_fm(**BASE), expected_doc="functional")
    with pytest.raises(DocsError, match="doc must be one of"):
        frontmatter.parse(_fm(**{**BASE, "doc": "readme"}))


def test_bad_format_version_rejected() -> None:
    for value in ("2", '"1"', "true"):
        text = _fm(**BASE).replace("format_version = 1", f"format_version = {value}")
        with pytest.raises(DocsError, match="unsupported format_version"):
            frontmatter.parse(text)


def test_bad_level_and_status_rejected() -> None:
    for level in ("module", "Project", "app"):
        with pytest.raises(DocsError, match="level must be one of"):
            frontmatter.parse(_fm(**{**BASE, "level": level}))
    for status in ("done", "Reviewed", "new"):
        with pytest.raises(DocsError, match="status must be one of"):
            frontmatter.parse(_fm(**{**BASE, "status": status}))


def test_bad_interface_source_rejected() -> None:
    for source in ("magic", "generated"):
        with pytest.raises(DocsError, match="interface_source must be one of"):
            frontmatter.parse(_fm(**{**BASE, "doc": "interface", "interface_source": source}))


def test_schema_size_limits() -> None:
    with pytest.raises(DocsError, match="need a title"):
        frontmatter.parse(_fm(**{**BASE, "doc": "functional"}), expected_doc="functional")
    with pytest.raises(DocsError, match="more than 64"):
        frontmatter.parse(_fm(**{**BASE, "doc": "functional", "title": "T", "code_paths": ["x"] * 65}))
    with pytest.raises(DocsError, match="more than 64"):
        frontmatter.parse(_fm(**{**BASE, "doc": "interface", "uses": ["x"] * 65}))
    with pytest.raises(DocsError, match="longer than 512"):
        frontmatter.parse(_fm(**{**BASE, "doc": "functional", "title": "x" * 513}))


def test_overrides_and_hashes_allowlists() -> None:
    for key in ("language", "platform", "package_name"):
        meta, _ = frontmatter.parse(_fm(**{**BASE, "doc": "functional", "title": "T", "overrides": {key: "v"}}))
        assert meta["overrides"] == {key: "v"}
    with pytest.raises(DocsError, match="overrides: unknown keys"):
        frontmatter.parse(_fm(**{**BASE, "doc": "functional", "title": "T", "overrides": {"color": "red"}}))
    meta, _ = frontmatter.parse(_fm(**{**BASE, "hashes": {"doc": "sha256:abc", "code": "sha256:def"}}))
    assert meta["hashes"] == {"doc": "sha256:abc", "code": "sha256:def"}
    with pytest.raises(DocsError, match="hashes: unknown keys"):
        frontmatter.parse(_fm(**{**BASE, "hashes": {"other": "x"}}))


# -- render -------------------------------------------------------------------------------------
FULL_META = {
    "format_version": 1,
    "id": "proj.app.comp",
    "parent": "proj.app",
    "level": "component",
    "doc": "functional",
    "status": "reviewed",
    "title": "Component",
    "code_paths": ["a/b.py::Class.method", "c.py"],
    "test_paths": ["tests/x.py"],
    "uses": [],
    "interface_source": None,
    "overrides": {"language": "python"},
    "hashes": {"doc": "sha256:1", "code": "sha256:2"},
}


def test_render_canonical_and_deterministic() -> None:
    # Dict insertion order must not leak into the output.
    shuffled = {k: FULL_META[k] for k in reversed(list(FULL_META))}
    out = frontmatter.render(shuffled)
    keys = [line.split(" =", 1)[0] for line in out.splitlines() if " = " in line]
    assert keys == ["format_version", "id", "parent", "level", "doc", "status", "title", "code_paths",
                    "test_paths", "overrides", "hashes"]
    assert out == frontmatter.render(dict(FULL_META))


def test_render_round_trips_through_parse() -> None:
    text = frontmatter.render(FULL_META) + "\nbody\n"
    meta, body = frontmatter.parse(text, expected_doc="functional")
    assert meta["id"] == FULL_META["id"]
    assert meta["title"] == FULL_META["title"]
    assert meta["code_paths"] == FULL_META["code_paths"]
    assert meta["test_paths"] == FULL_META["test_paths"]
    assert meta["overrides"] == FULL_META["overrides"]
    assert meta["hashes"] == FULL_META["hashes"]
    assert body == "\nbody\n"


def test_render_omits_empty_optional_but_always_writes_code_paths() -> None:
    out = frontmatter.render({k: v for k, v in FULL_META.items()
                              if k not in ("test_paths", "overrides", "hashes")} | {"test_paths": [], "hashes": {}})
    assert "test_paths" not in out
    assert "hashes" not in out
    assert "overrides" not in out
    assert "code_paths = []" in frontmatter.render({**FULL_META, "code_paths": []})


def test_render_round_trips_awkward_strings() -> None:
    # Quotes, backslashes, newlines and non-ASCII must survive a render/parse round trip.
    meta = {
        "format_version": 1,
        "id": "a",
        "parent": "",
        "level": "project",
        "doc": "functional",
        "status": "reviewed",
        "title": 'Quote " backslash \\ newline\ncafé — ünïcode',
        "code_paths": ['path with "quote".py'],
    }
    out = frontmatter.render(meta)
    assert sum(1 for line in out.splitlines() if line == "+++") == 2  # a newline never breaks the fences
    parsed, _ = frontmatter.parse(out, expected_doc="functional")
    assert parsed["title"] == meta["title"]
    assert parsed["code_paths"] == meta["code_paths"]
