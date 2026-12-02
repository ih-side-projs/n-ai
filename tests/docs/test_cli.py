"""``python -m nai docs ...``: the CLI entry point, exercised in-process via ``docs_main``."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from nai.docs import cli

from .conftest import ack_all, append_body, edit_frontmatter, write_config


@pytest.fixture
def run(demo_repo: Path):
    """Call ``docs_main`` with ``--repo`` pointing at the demo repo, capturing output."""
    def _run(argv: list[str], capsys):
        capsys.readouterr()  # drain anything printed by fixtures
        rc = cli.docs_main(["--repo", str(demo_repo), *argv])
        out, err = capsys.readouterr()
        return rc, out, err
    return _run


# --------------------------------------------------------------------------- check
def test_check_exits_zero_on_the_fixture(run, capsys):
    rc, out, _err = run(["check"], capsys)
    assert rc == 0
    assert "0 errors" in out
    assert "0 warnings" in out


def test_check_exits_one_after_introducing_an_error(run, demo_docs, capsys):
    append_body(demo_docs / "app" / "core" / "design.md", "\n<!-- nai:todo -->\n")
    rc, out, _err = run(["check"], capsys)
    assert rc == 1
    assert "ERROR" in out


def test_check_strict_fails_on_a_warning(run, demo_docs, capsys):
    edit_frontmatter(demo_docs / "app" / "core" / "functional.md", overrides={"language": "cobol"})
    rc_normal, _out, _err = run(["check"], capsys)
    assert rc_normal == 0
    rc_strict, _out, _err = run(["check", "--strict"], capsys)
    assert rc_strict == 1


def test_check_json_parses(run, capsys):
    rc, out, _err = run(["check", "--json"], capsys)
    assert rc == 0
    payload = json.loads(out)
    assert payload["counts"]["error"] == 0
    assert isinstance(payload["findings"], list)


def test_check_fast_skips_regeneration(run, demo_repo, capsys):
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + "\n\ndef extra() -> None:\n    \"\"\"Extra.\"\"\"\n",
                    encoding="utf-8")
    assert run(["check"], capsys)[0] == 1
    assert run(["check", "--fast"], capsys)[0] == 0


def test_check_verbose_includes_info(run, capsys):
    _rc, out, _err = run(["check", "-v"], capsys)
    assert "INFO" in out


def test_check_without_a_docs_root_exits_zero_and_writes_stderr(tmp_path, capsys):
    rc = cli.docs_main(["--repo", str(tmp_path), "check"])
    out, err = capsys.readouterr()
    assert rc == 0
    assert out == ""
    assert "no unit docs found" in err


# --------------------------------------------------------------------------- index
def test_index_check_succeeds_when_current(run, capsys):
    rc, out, _err = run(["index", "--check"], capsys)
    assert rc == 0
    assert "up to date" in out


def test_index_check_fails_when_out_of_date(run, demo_docs, capsys):
    (demo_docs / "INDEX.md").write_text("stale\n", encoding="utf-8")
    rc, out, _err = run(["index", "--check"], capsys)
    assert rc == 1
    assert "out of date" in out


def test_index_writes_the_file(run, demo_docs, capsys):
    (demo_docs / "INDEX.md").unlink()
    rc, out, _err = run(["index"], capsys)
    assert rc == 0
    assert "wrote" in out
    assert run(["index", "--check"], capsys)[0] == 0


# --------------------------------------------------------------------------- pack
def test_pack_table_prints_a_total_row(run, capsys):
    rc, out, _err = run(["pack", "demo.app.core", "--table"], capsys)
    assert rc == 0
    assert "TOTAL" in out


def test_pack_json_parses(run, capsys):
    rc, out, _err = run(["pack", "demo.app.core", "--json"], capsys)
    assert rc == 0
    assert json.loads(out)["unit"] == "demo.app.core"


def test_pack_over_max_tokens_exits_one(run, demo_docs, capsys):
    write_config(demo_docs, "max_pack_tokens = 10\n")
    rc, _out, err = run(["pack", "demo.app.core"], capsys)
    assert rc == 1
    assert "max_pack_tokens" in err


def test_pack_unknown_unit_exits_one(run, capsys):
    rc, _out, err = run(["pack", "demo.nope"], capsys)
    assert rc == 1
    assert "unknown unit" in err


def test_pack_with_code_includes_source(run, capsys):
    rc, out, _err = run(["pack", "demo.app.runner", "--with-code"], capsys)
    assert rc == 0
    assert "def run(" in out


# --------------------------------------------------------------------------- show
def test_show_pointer_prints_only_that_function(run, capsys):
    rc, out, _err = run(["show", "pkg/app.py::run"], capsys)
    assert rc == 0
    assert "def run(" in out
    assert "def normalize(" not in out
    assert "def _secret(" not in out


def test_show_unit_lists_pointers(run, capsys):
    rc, out, _err = run(["show", "demo.app.core"], capsys)
    assert rc == 0
    assert "code_paths: pkg/core.py" in out


def test_show_unit_lists_both_pointer_kinds(run, demo_docs, capsys):
    edit_frontmatter(demo_docs / "app" / "core" / "functional.md",
                     code_paths=["pkg/core.py"], test_paths=["pkg/app.py"])
    rc, out, _err = run(["show", "demo.app.core"], capsys)
    assert rc == 0
    assert "code_paths: pkg/core.py" in out
    assert "test_paths: pkg/app.py" in out


# --------------------------------------------------------------------------- stale / ack
def test_stale_lists_nothing_right_after_ack(run, demo_repo, demo_docs, capsys):
    ack_all(demo_repo, demo_docs)
    rc, out, _err = run(["stale"], capsys)
    assert rc == 0
    assert "nothing stale" in out


def test_stale_lists_a_change_after_a_code_edit(run, demo_repo, demo_docs, capsys):
    ack_all(demo_repo, demo_docs)
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8").replace("return text.strip().lower()", "return text.strip()"),
                    encoding="utf-8")
    rc, out, _err = run(["stale"], capsys)
    assert rc == 0
    assert "demo.app.core" in out
    assert "code changed" in out


def test_stale_json_parses(run, demo_repo, demo_docs, capsys):
    ack_all(demo_repo, demo_docs)
    rc, out, _err = run(["stale", "--json"], capsys)
    assert rc == 0
    assert json.loads(out) == []


def test_ack_without_units_or_all_exits_one(run, capsys):
    rc, _out, err = run(["ack"], capsys)
    assert rc == 1
    assert "name the units" in err


def test_ack_named_unit_writes_hashes(run, capsys):
    rc, out, _err = run(["ack", "demo.app.core"], capsys)
    assert rc == 0
    assert "acknowledged" in out


def test_ack_all_acknowledges_every_unit(run, demo_tree, capsys):
    rc, out, _err = run(["ack", "--all"], capsys)
    assert rc == 0
    assert "acknowledged" in out
    rc, out, _err = run(["stale"], capsys)
    assert "nothing stale" in out


def test_ack_unknown_unit_exits_one(run, capsys):
    rc, _out, err = run(["ack", "demo.nope"], capsys)
    assert rc == 1
    assert "unknown units" in err


# --------------------------------------------------------------------------- sync
def test_sync_reports_up_to_date(run, capsys):
    rc, out, _err = run(["sync"], capsys)
    assert rc == 0
    assert "up to date" in out


def test_sync_reports_updates(run, demo_repo, capsys):
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + "\n\ndef extra() -> None:\n    \"\"\"Extra.\"\"\"\n",
                    encoding="utf-8")
    rc, out, _err = run(["sync"], capsys)
    assert rc == 0
    assert "updated:" in out
    assert "demo.app.core" in out


def test_sync_named_unit(run, demo_repo, capsys):
    core = demo_repo / "pkg" / "core.py"
    core.write_text(core.read_text(encoding="utf-8") + "\n\ndef extra() -> None:\n    \"\"\"Extra.\"\"\"\n",
                    encoding="utf-8")
    rc, out, _err = run(["sync", "demo.app.core"], capsys)
    assert rc == 0
    assert "demo.app.core" in out
    assert run(["check"], capsys)[0] == 0


# --------------------------------------------------------------------------- scaffold
def test_scaffold_creates_a_project_then_a_child(tmp_path, capsys):
    docs = tmp_path / "docs" / "units"
    rc = cli.docs_main(["--repo", str(tmp_path), "scaffold", "shop", "--level", "project", "--title", "Shop"])
    out, _err = capsys.readouterr()
    assert rc == 0
    assert "created" in out
    assert (docs / "functional.md").is_file()

    rc = cli.docs_main(["--repo", str(tmp_path), "scaffold", "shop.web", "--level", "application",
                        "--parent", "shop", "--title", "Shop web"])
    out, _err = capsys.readouterr()
    assert rc == 0
    assert (docs / "web" / "functional.md").is_file()


def test_scaffold_unknown_parent_exits_one(tmp_path, capsys):
    docs = tmp_path / "docs" / "units"
    docs.mkdir(parents=True)
    rc = cli.docs_main(["--repo", str(tmp_path), "scaffold", "shop.web", "--level", "application",
                        "--parent", "shop", "--title", "Shop web"])
    _out, err = capsys.readouterr()
    assert rc == 1
    assert "not found" in err


def test_scaffold_child_without_a_docs_root_exits_one(tmp_path, capsys):
    rc = cli.docs_main(["--repo", str(tmp_path), "scaffold", "shop.web", "--level", "application",
                        "--parent", "shop", "--title", "Shop web"])
    _out, err = capsys.readouterr()
    assert rc == 1
    assert "scaffold the project first" in err


# --------------------------------------------------------------------------- dispatch errors
def test_unknown_action_is_an_argparse_error(demo_repo, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.docs_main(["--repo", str(demo_repo), "bogus"])
    assert exc.value.code == 2


def test_parser_is_exported_for_documentation():
    parser = cli.build_parser()
    actions = parser._subparsers._group_actions[0].choices
    assert {"check", "pack", "show", "stale", "ack", "sync", "scaffold", "index"} <= set(actions)


def test_sync_reports_a_failing_unit_and_keeps_going(demo_repo, demo_docs, capsys):
    from nai.docs.cli import docs_main

    core = demo_docs / "app" / "core" / "interface.md"
    core.write_text(core.read_text().replace('kind="python-api"', 'kind="json-schema" target="missing/*.json"'))
    runner_code = demo_repo / "pkg" / "app.py"
    runner_code.write_text(runner_code.read_text() + "\n\ndef extra(x: int) -> int:\n    return x\n")
    runner = demo_docs / "app" / "runner" / "interface.md"
    runner.write_text(runner.read_text().replace("pkg/app.py::run", "pkg/app.py"))
    rc = docs_main(["--repo", str(demo_repo), "sync"])
    captured = capsys.readouterr()
    assert rc == 1
    assert "demo.app.core" in captured.err
    assert "updated: demo.app.runner" in captured.out      # a later unit was still synced
