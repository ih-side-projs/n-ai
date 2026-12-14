"""``nai docs check``: each failure mode gets one focused test (design sections 3-7)."""
from __future__ import annotations

import json

import pytest

from nai.docs import check as checks
from nai.docs import markdown

from .conftest import ack_all, append_body, edit_frontmatter, findings_for, write_config


def _messages(findings) -> list[str]:
    return [f.message for f in findings]


def _assert_has(findings, level: str, needle: str) -> None:
    assert any(f.level == level and needle in f.message for f in findings), (
        f"no {level} finding containing {needle!r}; got {[(f.level, f.message) for f in findings]}"
    )


# --------------------------------------------------------------------------- clean
def test_clean_fixture_has_no_errors_or_warnings(demo_tree):
    findings = checks.check(demo_tree)
    counts = checks.summarize(findings)
    assert counts["error"] == 0, _messages(findings)
    assert counts["warning"] == 0, _messages(findings)


def test_clean_fixture_covers_every_unit(demo_tree):
    assert sorted(demo_tree.units) == ["demo", "demo.app", "demo.app.core", "demo.app.runner"]


# --------------------------------------------------------------------------- prose caps
def test_prose_over_cap_is_an_error(demo_docs, reload_tree):
    body = "\n\n" + ("word " * 500) + "\n"
    append_body(demo_docs / "app" / "core" / "functional.md", body)
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "prose is")


def test_caps_override_changes_the_outcome(demo_docs, reload_tree):
    append_body(demo_docs / "app" / "core" / "functional.md", "\n\n" + ("word " * 500) + "\n")
    write_config(demo_docs, '[caps]\n"component.functional" = 100000\n')
    findings = findings_for(reload_tree())
    assert not any("prose is" in m for m in _messages(findings)), _messages(findings)


def test_invalid_cap_config_is_reported(demo_docs, reload_tree):
    write_config(demo_docs, '[caps]\n"component.functional" = 0\n')
    findings = reload_tree().findings
    _assert_has(findings, "error", "invalid cap")


# --------------------------------------------------------------------------- placeholders
def test_leftover_todo_placeholder_is_an_error(demo_docs, reload_tree):
    path = demo_docs / "app" / "core" / "design.md"
    path.write_text(path.read_text(encoding="utf-8") + "\n<!-- nai:todo still here -->\n", encoding="utf-8")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "nai:todo")


# --------------------------------------------------------------------------- machine blocks
def test_machine_block_outside_interface_is_an_error(demo_docs, reload_tree):
    append_body(demo_docs / "app" / "core" / "design.md",
                '\n```nai-interface kind="python-api"\nx\n```\n')
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "belong in interface.md only")


def test_machine_block_over_warn_is_a_warning(demo_docs, reload_tree):
    write_config(demo_docs, "machine_block_warn = 1\nmachine_block_max = 100000\n")
    findings = findings_for(reload_tree())
    _assert_has(findings, "warning", "consider splitting")


def test_machine_block_over_max_is_an_error(demo_docs, reload_tree):
    write_config(demo_docs, "machine_block_warn = 1\nmachine_block_max = 2\n")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "split this unit into sub-components")


def test_contract_block_with_invalid_json_is_an_error(demo_docs, reload_tree):
    append_body(demo_docs / "app" / "core" / "interface.md",
                '\n```nai-interface kind="contract"\n{ not valid json\n```\n')
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "contract block is not valid JSON")


def test_unknown_interface_kind_is_an_error(demo_docs, reload_tree):
    append_body(demo_docs / "app" / "core" / "interface.md",
                '\n```nai-interface kind="bogus"\nx\n```\n')
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "unknown nai-interface kind")


def test_hand_edited_python_api_block_does_not_match(demo_docs, reload_tree):
    path = demo_docs / "app" / "core" / "interface.md"
    text = path.read_text(encoding="utf-8")
    assert "def normalize(" in text
    path.write_text(text.replace("def normalize(", "def normalize_edited(", 1), encoding="utf-8")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "does not match the code")


def test_code_changed_after_sync_reports_mismatch(demo_repo, demo_docs, reload_tree):
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + '\n\ndef extra(x: int) -> int:\n    """Extra."""\n    return x\n',
                    encoding="utf-8")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "does not match the code")


def test_regenerate_false_skips_extraction(demo_repo, demo_docs, reload_tree):
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + '\n\ndef extra(x: int) -> int:\n    """Extra."""\n    return x\n',
                    encoding="utf-8")
    findings = checks.check(reload_tree(), regenerate=False)
    assert not any("does not match the code" in m for m in _messages(findings)), _messages(findings)


# --------------------------------------------------------------------------- links
def test_broken_relative_link_is_an_error(demo_docs, reload_tree):
    append_body(demo_docs / "app" / "core" / "design.md", "\n\nSee [the missing doc](missing.md).\n")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "broken link")


def test_link_escaping_the_repo_is_an_error(demo_docs, reload_tree):
    append_body(demo_docs / "app" / "core" / "design.md", "\n\nSee [outside](../../../../../outside.md).\n")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "outside the repository")


def test_valid_relative_link_is_accepted(demo_docs, reload_tree):
    append_body(demo_docs / "app" / "core" / "design.md", "\n\nSee [the project](../interface.md).\n")
    findings = findings_for(reload_tree())
    assert not any("link" in m for m in _messages(findings)), _messages(findings)


# --------------------------------------------------------------------------- pointers
def test_code_path_to_missing_file_is_an_error(demo_docs, reload_tree):
    edit_frontmatter(demo_docs / "app" / "core" / "functional.md", code_paths=["pkg/missing.py"])
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "code_paths")


def test_code_path_to_unknown_symbol_is_an_error(demo_docs, reload_tree):
    edit_frontmatter(demo_docs / "app" / "core" / "functional.md", code_paths=["pkg/core.py::nope"])
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "symbol 'nope' is not defined")


def test_pointer_escaping_the_repo_is_an_error(demo_docs, reload_tree):
    edit_frontmatter(demo_docs / "app" / "core" / "functional.md", code_paths=["../outside.py"])
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "must not contain '..'")


# --------------------------------------------------------------------------- uses
def test_uses_unknown_unit_is_an_error(demo_docs, reload_tree):
    edit_frontmatter(demo_docs / "app" / "runner" / "interface.md", uses=["demo.app.core", "demo.nope"])
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "uses unknown unit 'demo.nope'")


def test_uses_itself_is_an_error(demo_docs, reload_tree):
    edit_frontmatter(demo_docs / "app" / "runner" / "interface.md", uses=["demo.app.runner"])
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "a unit cannot use itself")


def test_missing_uses_is_caught_by_the_import_check(demo_docs, reload_tree):
    edit_frontmatter(demo_docs / "app" / "runner" / "interface.md", uses=[])
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "uses does not list 'demo.app.core'")


# --------------------------------------------------------------------------- summary/index
def test_summary_over_limit_is_an_error(demo_docs, reload_tree):
    write_config(demo_docs, "index_summary_max = 3\n")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "summary sentence is")


def test_missing_index_is_an_error(demo_docs, reload_tree):
    (demo_docs / "INDEX.md").unlink()
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "missing: run `nai docs index`")


def test_hand_edited_index_is_an_error(demo_docs, reload_tree):
    path = demo_docs / "INDEX.md"
    path.write_text(path.read_text(encoding="utf-8") + "- hand edited\n", encoding="utf-8")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "out of date")


# --------------------------------------------------------------------------- requirements
def test_duplicate_requirement_id_across_two_units_is_an_error(demo_docs, reload_tree):
    append_body(demo_docs / "functional.md", "\n\n- **R1** The project is demonstrated.\n")
    append_body(demo_docs / "app" / "functional.md", "\n\n- **R1** The app is demonstrated.\n")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "requirement R1 is also defined in")


REQ_CONFIG = '[requirements]\nprefixes = ["R"]\nreferences = ["pkg"]\n'


def test_undefined_requirement_reference_is_an_error(demo_repo, demo_docs, reload_tree):
    write_config(demo_docs, REQ_CONFIG)
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + "\n\n# R7\n", encoding="utf-8")
    findings = findings_for(reload_tree())
    _assert_has(findings, "error", "references requirement R7, which no unit doc defines")


def test_defined_requirement_reference_is_accepted(demo_repo, demo_docs, reload_tree):
    write_config(demo_docs, REQ_CONFIG)
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + "\n\n# R7\n", encoding="utf-8")
    append_body(demo_docs / "functional.md", "\n\n- **R7** Demo requirement.\n")
    findings = findings_for(reload_tree())
    assert not any("R7" in m for m in _messages(findings)), _messages(findings)


def test_requirement_prefix_from_config_is_parsed(demo_docs, reload_tree):
    write_config(demo_docs, REQ_CONFIG)
    loaded = reload_tree()
    assert loaded.config.requirement_prefixes == ["R"]
    assert loaded.config.requirement_regex().search("# R12") is not None


# --------------------------------------------------------------------------- staleness
def test_staleness_code_change_warns(demo_repo, demo_docs, reload_tree):
    ack_all(demo_repo, demo_docs)
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + "\n# a comment that changes the code hash\n", encoding="utf-8")
    findings = findings_for(reload_tree())
    _assert_has(findings, "warning", "code changed since the last ack")


def test_staleness_doc_change_warns(demo_docs, demo_repo, reload_tree):
    ack_all(demo_repo, demo_docs)
    append_body(demo_docs / "app" / "core" / "design.md", "\n\nA new design sentence.\n")
    findings = findings_for(reload_tree())
    _assert_has(findings, "warning", "doc changed since the last ack")


def test_staleness_whitespace_only_edit_does_not_warn(demo_repo, demo_docs, reload_tree):
    ack_all(demo_repo, demo_docs)
    path = demo_docs / "app" / "core" / "design.md"
    path.write_text(path.read_text(encoding="utf-8") + "\n\n\n   \n", encoding="utf-8")
    findings = findings_for(reload_tree())
    assert not any("doc changed since the last ack" in m for m in _messages(findings)), _messages(findings)


def test_never_acknowledged_is_an_info_note(demo_tree):
    findings = checks.check(demo_tree)
    assert any(f.level == "info" and "never acknowledged" in f.message for f in findings)


# --------------------------------------------------------------------------- language
def test_unsupported_language_override_is_a_warning(demo_docs, reload_tree):
    edit_frontmatter(demo_docs / "app" / "core" / "functional.md", overrides={"language": "cobol"})
    findings = findings_for(reload_tree())
    _assert_has(findings, "warning", "language 'cobol' is not supported")


# --------------------------------------------------------------------------- markdown semantics
def test_prose_ignores_machine_blocks():
    body = "Prose only.\n\n```nai-interface kind=\"contract\"\n{}\n```\n"
    assert markdown.prose(body).strip() == "Prose only."


@pytest.mark.parametrize("text,expected", [
    ("A summary. A second one.", "A summary."),
    ("No terminator here", "No terminator here"),
])
def test_summary_takes_first_sentence(text, expected):
    assert markdown.summary(text) == expected


def test_check_json_shape(demo_tree):
    findings = checks.check(demo_tree)
    payload = {"counts": checks.summarize(findings), "findings": [f.to_dict() for f in findings]}
    assert json.loads(json.dumps(payload))["counts"]["error"] == 0


def test_decision_id_in_decisions_doc_counts_as_defined(demo_repo, demo_docs, reload_tree):
    from nai.docs import frontmatter

    write_config(demo_docs, REQ_CONFIG.replace('"R"', '"R", "D"') if '"R"' in REQ_CONFIG else REQ_CONFIG)
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + "\n\n# D9\n", encoding="utf-8")
    meta = {"format_version": 1, "id": "demo", "parent": "", "level": "project", "doc": "decisions", "status": "reviewed"}
    (demo_docs / "decisions.md").write_text(
        frontmatter.render(meta) + "\n# Decisions\n\n- **D9** Structured output falls back to validate-and-repair.\n",
        encoding="utf-8")
    messages = _messages(findings_for(reload_tree()))
    assert not any("D9" in m for m in messages), messages


def test_from_package_import_submodule_depends_on_the_submodule_only(tmp_path):
    from nai.docs.check import _imported_modules

    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("VALUE = 1\n")
    (tmp_path / "pkg" / "layout.py").write_text("")
    assert _imported_modules("from pkg import layout\n", "x.py", tmp_path) == {"pkg.layout"}
    assert _imported_modules("from pkg import VALUE\n", "x.py", tmp_path) == {"pkg"}
    assert _imported_modules("from pkg import layout, VALUE\n", "x.py", tmp_path) == {"pkg", "pkg.layout"}
