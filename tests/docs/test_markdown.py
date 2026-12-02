"""Markdown helpers: machine blocks, prose, requirements, links, summaries, hashes."""
from __future__ import annotations

import pytest

from nai.docs import markdown
from nai.docs.model import DocsError

BODY = """# Unit

Intro prose. Second sentence.

## Requirements
- **STO-3** The runner is the only writer.
* **R2** Archived projects are hidden.

```nai-interface kind="python-api" target="nai/store.py"
def f(a: int) -> str: ...
```

More prose after the block.

## Notes
- **NOT-A-REQ** not in the requirements section.
"""


# -- machine_blocks -----------------------------------------------------------------------------
def test_machine_blocks_extract_kind_and_target() -> None:
    blocks = markdown.machine_blocks(BODY)
    assert len(blocks) == 1
    block = blocks[0]
    assert block.kind == "python-api"
    assert block.target == "nai/store.py"
    assert block.body == "def f(a: int) -> str: ...\n"
    assert BODY[block.start:block.end].startswith('```nai-interface kind="python-api"')
    assert BODY[block.start:block.end].rstrip("\n").endswith("```")


def test_machine_blocks_kinds_and_default_target() -> None:
    body = (
        '```nai-interface kind="cli"\nx\n```\n'
        '```nai-interface kind="http-routes" target="app"\ny\n```\n'
    )
    assert [(b.kind, b.target) for b in markdown.machine_blocks(body)] == [("cli", ""), ("http-routes", "app")]
    for kind in ("contract", "python-api", "http-routes", "cli", "sql-schema", "job-kinds", "json-schema"):
        assert markdown.machine_blocks(f'```nai-interface kind="{kind}"\nx\n```')[0].kind == kind
    assert markdown.machine_blocks("plain prose only") == []
    assert markdown.machine_blocks('```nai-interface kind="cli"\nnever closed\n') == []


@pytest.mark.parametrize(
    "attrs",
    ["kind=\"cli\" junk", "kind='cli'", 'kind="cli" target="a" extra=1', 'kind="cli"=oops'],
)
def test_machine_blocks_malformed_attributes_rejected(attrs: str) -> None:
    with pytest.raises(DocsError, match="malformed nai-interface attributes"):
        markdown.machine_blocks(f"```nai-interface {attrs}\nx\n```")


def test_machine_blocks_missing_or_unknown_kind_rejected() -> None:
    with pytest.raises(DocsError, match="unknown nai-interface kind"):
        markdown.machine_blocks('```nai-interface kind="bogus"\nx\n```')
    with pytest.raises(DocsError, match="unknown nai-interface kind"):
        markdown.machine_blocks('```nai-interface target="x"\nx\n```')


def test_machine_blocks_unknown_attribute_rejected() -> None:
    with pytest.raises(DocsError, match="unknown nai-interface attributes"):
        markdown.machine_blocks('```nai-interface kind="cli" flavour="x"\nx\n```')


# -- prose --------------------------------------------------------------------------------------
def test_prose_strips_blocks_and_tokens() -> None:
    out = markdown.prose(BODY)
    assert "nai-interface" not in out
    assert "Intro prose." in out and "More prose after the block." in out
    assert markdown.prose("\n\n  hello  \n\n") == "hello"
    assert markdown.prose_tokens("a" * 400) == 100
    huge = "prose\n\n```nai-interface kind=\"cli\"\n" + "x" * 4000 + "\n```\n"
    assert markdown.prose_tokens(huge) < markdown.estimate_tokens(huge)


# -- replace_block_body -------------------------------------------------------------------------
def test_replace_block_body_keeps_fences_and_neighbours() -> None:
    block = markdown.machine_blocks(BODY)[0]
    out = markdown.replace_block_body(BODY, block, "NEW_LINE\nsecond")
    assert "NEW_LINE\nsecond\n```" in out
    assert "Intro prose." in out
    assert "More prose after the block." in out
    # The fence header is preserved verbatim.
    assert '```nai-interface kind="python-api" target="nai/store.py"\n' in out


def test_replace_block_body_empty_and_single() -> None:
    body = '```nai-interface kind="cli"\nold\n```\nafter\n'
    assert markdown.replace_block_body(body, markdown.machine_blocks(body)[0], "") == \
        '```nai-interface kind="cli"\n```\nafter\n'
    two = '```nai-interface kind="cli"\na\n```\nmid\n```nai-interface kind="cli"\nb\n```\n'
    out = markdown.replace_block_body(two, markdown.machine_blocks(two)[0], "A")
    assert out.count("A") == 1 and "b\n```" in out


# -- normalized_hash ----------------------------------------------------------------------------
def test_normalized_hash_ignores_whitespace_only() -> None:
    assert markdown.normalized_hash("a  b\n c") == markdown.normalized_hash("a b c")
    assert markdown.normalized_hash("  lead\ntrail  ") == markdown.normalized_hash("lead trail")
    assert markdown.normalized_hash("a b c") != markdown.normalized_hash("a b d")
    assert markdown.normalized_hash("x").startswith("sha256:")


# -- requirements -------------------------------------------------------------------------------
def test_requirements_parses_section() -> None:
    assert markdown.requirements(BODY) == [
        ("STO-3", "The runner is the only writer."),
        ("R2", "Archived projects are hidden."),
    ]
    assert all(rid != "NOT-A-REQ" for rid, _ in markdown.requirements(BODY))


def test_requirements_ignores_non_bold_bad_ids_and_blocks() -> None:
    body = "## Requirements\n- plain item\n- **bad id!** x\n- **9ABC** y\n- **ABC-9** real\n"
    assert markdown.requirements(body) == [("ABC-9", "real")]
    assert markdown.requirements("## Requirements\n- **STO-3** one; two.\n") == [("STO-3", "one; two.")]
    blocked = '## Requirements\n- **A-1** real\n```nai-interface kind="cli"\n- **B-2** hidden\n```\n'
    assert markdown.requirements(blocked) == [("A-1", "real")]


# -- links --------------------------------------------------------------------------------------
def test_links_relative_and_filtered() -> None:
    assert markdown.links("[a](./x.md) [b](y.md) ![img](pic.png)") == ["./x.md", "y.md", "pic.png"]
    body = "[w](https://e.x) [m](mailto:a@b) [anc](#top) [t](tel:123) [r](./real.md#frag)"
    assert markdown.links(body) == ["./real.md"]
    assert markdown.links('[real](a.md)\n```nai-interface kind="cli"\n[fake](b.md)\n```\n') == ["a.md"]


# -- summary ------------------------------------------------------------------------------------
def test_summary_first_sentence_of_first_paragraph() -> None:
    assert markdown.summary(BODY) == "Intro prose."


def test_summary_skips_leading_noise_strips_emphasis_and_ignores_blocks() -> None:
    assert markdown.summary("# Title\n<!-- hidden -->\n\nReal opening. More text.") == "Real opening."
    assert markdown.summary("- item one\n- item two\n\nParagraph follows. End.") == "Paragraph follows."
    assert markdown.summary("This is **bold** and `code`. Next.") == "This is bold and code."
    assert markdown.summary("No period here") == "No period here"
    body = '```nai-interface kind="cli"\nnot prose.\n```\n\nReal summary here. Later.'
    assert markdown.summary(body) == "Real summary here."


def test_decision_ids_are_read_from_any_section():
    body = "# Decisions\n\n- **D9** Structured output falls back to validate-and-repair.\n\n## Older\n- **DEC-a-1** x\n"
    assert markdown.decision_ids(body) == [("D9", "Structured output falls back to validate-and-repair."), ("DEC-a-1", "x")]
