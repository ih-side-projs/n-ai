"""``nai.docs.extract``: interface extractors and their trust boundary (design sections 3.4, 9)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from nai.docs import extract
from nai.docs.markdown import MachineBlock
from nai.docs.model import DocsError

from .conftest import load_tree


def _block(kind: str, target: str = "", body: str = "") -> MachineBlock:
    return MachineBlock(kind, target, body, 0, 0)


def _write_schema(root: Path, rel: str, payload: object) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


# --------------------------------------------------------------------------- python-api
def test_python_api_for_whole_file(demo_repo, demo_docs):
    loaded = load_tree(demo_repo, demo_docs)
    out = extract.generate(_block("python-api"), loaded.units["demo.app.core"], demo_repo)
    assert "def normalize(" in out
    assert "class Counter" in out
    assert "def _secret(" not in out


def test_python_api_for_symbol_pointer(demo_repo, demo_docs):
    loaded = load_tree(demo_repo, demo_docs)
    out = extract.generate(_block("python-api"), loaded.units["demo.app.runner"], demo_repo)
    assert "def run(" in out
    assert "def normalize(" not in out


def test_python_api_explicit_target(demo_repo, demo_docs):
    loaded = load_tree(demo_repo, demo_docs)
    out = extract.generate(_block("python-api", target="pkg/app.py"), loaded.units["demo.app.core"], demo_repo)
    assert "def run(" in out
    assert "def normalize(" not in out


def test_python_api_with_no_code_raises(demo_repo, demo_docs):
    loaded = load_tree(demo_repo, demo_docs)
    with pytest.raises(DocsError, match="no code_paths"):
        extract.generate(_block("python-api"), loaded.units["demo.app"], demo_repo)


def test_python_api_output_is_deterministic(demo_repo, demo_docs):
    loaded = load_tree(demo_repo, demo_docs)
    unit = loaded.units["demo.app.core"]
    assert extract.generate(_block("python-api"), unit, demo_repo) == extract.generate(_block("python-api"), unit, demo_repo)


# --------------------------------------------------------------------------- json-schema
def test_json_schema_reports_sha_properties_and_required(tmp_path):
    _write_schema(tmp_path, "schemas/item.json",
                  {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}, "name": {}}})
    out = extract.generate(_block("json-schema", target="schemas/item.json"), _dummy_unit(), tmp_path)
    assert "schemas/item.json  sha256:" in out
    assert "properties: id, name" in out
    assert "required: id" in out


def test_json_schema_sha_matches_file(tmp_path):
    import hashlib

    path = _write_schema(tmp_path, "schemas/item.json", {"properties": {}})
    out = extract.generate(_block("json-schema", target="schemas/item.json"), _dummy_unit(), tmp_path)
    assert hashlib.sha256(path.read_bytes()).hexdigest()[:16] in out


def test_json_schema_non_json_raises(tmp_path):
    path = tmp_path / "schemas" / "bad.json"
    path.parent.mkdir(parents=True)
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(DocsError, match="is not JSON"):
        extract.generate(_block("json-schema", target="schemas/bad.json"), _dummy_unit(), tmp_path)


def test_json_schema_no_matches_raises(tmp_path):
    (tmp_path / "schemas").mkdir()
    with pytest.raises(DocsError, match="matches no files"):
        extract.generate(_block("json-schema", target="schemas/*.json"), _dummy_unit(), tmp_path)


def test_json_schema_needs_a_target(tmp_path):
    with pytest.raises(DocsError, match="needs target"):
        extract.generate(_block("json-schema"), _dummy_unit(), tmp_path)


# --------------------------------------------------------------------------- contract
def test_contract_returns_valid_json_object():
    block = _block("contract", body='{"a": 1}')
    assert extract.generate(block, _dummy_unit(), Path(".")) == '{"a": 1}'


@pytest.mark.parametrize("body", ["{ not json", "[1, 2]"])
def test_contract_rejects_invalid_or_non_object(body):
    with pytest.raises(DocsError):
        extract.generate(_block("contract", body=body), _dummy_unit(), Path("."))


def test_unknown_kind_raises():
    with pytest.raises(DocsError, match="no extractor"):
        extract.generate(_block("bogus"), _dummy_unit(), Path("."))


# --------------------------------------------------------------------------- trust gating
TRUSTED_KINDS = ["cli", "http-routes", "job-kinds", "sql-schema"]


@pytest.mark.parametrize("kind", TRUSTED_KINDS)
@pytest.mark.parametrize("target", ["os:getcwd", "pkg.core:normalize", "json:loads"])
def test_untrusted_targets_are_refused(kind, target):
    with pytest.raises(DocsError, match="only N-AI's own modules"):
        extract.generate(_block(kind, target=target), _dummy_unit(), Path("."))


@pytest.mark.parametrize("kind", TRUSTED_KINDS)
def test_missing_target_is_refused(kind):
    with pytest.raises(DocsError, match="needs target"):
        extract.generate(_block(kind), _dummy_unit(), Path("."))


@pytest.mark.parametrize("kind", TRUSTED_KINDS)
def test_target_without_attr_is_refused(kind):
    with pytest.raises(DocsError, match="not callable|not found|must be"):
        extract.generate(_block(kind, target="nai.docs.model"), _dummy_unit(), Path("."))


def test_unresolvable_attr_is_refused():
    with pytest.raises(DocsError, match="'nope' not found"):
        extract.generate(_block("cli", target="nai.docs.cli:nope"), _dummy_unit(), Path("."))


# --------------------------------------------------------------------------- positive, real modules
def _run(kind: str, target: str) -> str:
    return extract.generate(_block(kind, target=target), _dummy_unit(), Path("."))


def test_cli_extractor_lists_docs_check_and_strict():
    out = _run("cli", "nai.docs.cli:build_parser")
    assert "nai docs check" in out
    assert "--strict" in out


def test_cli_extractor_is_deterministic():
    assert _run("cli", "nai.docs.cli:build_parser") == _run("cli", "nai.docs.cli:build_parser")


def test_job_kinds_lists_implement_and_planner():
    out = _run("job-kinds", "nai.build.plugin:register")
    assert "implement" in out
    assert "planner " in out


def test_job_kinds_is_deterministic():
    assert _run("job-kinds", "nai.build.plugin:register") == _run("job-kinds", "nai.build.plugin:register")


def test_sql_schema_contains_projects_table():
    out = _run("sql-schema", "nai.store:Store")
    assert 'CREATE TABLE "projects"' in out or "CREATE TABLE projects" in out


def test_sql_schema_is_deterministic():
    assert _run("sql-schema", "nai.store:Store") == _run("sql-schema", "nai.store:Store")


def test_http_routes_contain_get_and_projects():
    out = _run("http-routes", "nai.web.app:create_app")
    assert "GET" in out
    assert "/projects" in out


def test_http_routes_is_deterministic():
    assert _run("http-routes", "nai.web.app:create_app") == _run("http-routes", "nai.web.app:create_app")


# --------------------------------------------------------------------------- argparse restoration
def test_cli_extractor_restores_parse_args():
    original = argparse.ArgumentParser.parse_args
    original_known = argparse.ArgumentParser.parse_known_args
    _run("cli", "nai.docs.cli:build_parser")
    assert argparse.ArgumentParser.parse_args is original
    assert argparse.ArgumentParser.parse_known_args is original_known


def test_cli_extractor_restores_parse_args_after_exception():
    original = argparse.ArgumentParser.parse_args
    original_known = argparse.ArgumentParser.parse_known_args
    # ``_load(args)`` needs a Namespace, so calling it with ``[]`` raises while parse_args is patched.
    with pytest.raises(AttributeError):
        _run("cli", "nai.docs.cli:_load")
    assert argparse.ArgumentParser.parse_args is original
    assert argparse.ArgumentParser.parse_known_args is original_known


def test_cli_extractor_enters_a_main_entry_point():
    """A ``main(argv=None)`` entry point is called with an empty argv, never the real one."""
    out = _run("cli", "nai.docs.cli:docs_main")
    assert "nai docs" in out


# --------------------------------------------------------------------------- helpers
def _dummy_unit():
    from pathlib import Path as _Path

    from nai.docs.model import Unit

    return Unit("demo", "", "project", _Path("."))


def test_generate_strips_trailing_newlines():
    block = _block("contract", body='{"a": 1}\n\n')
    assert extract.generate(block, _dummy_unit(), Path(".")) == '{"a": 1}'


def test_sql_schema_table_filter():
    from pathlib import Path

    from nai.docs import extract
    from nai.docs.markdown import MachineBlock
    from nai.docs.model import DocsError, Unit

    unit = Unit("x", "", "component", Path("."))
    out = extract.generate(MachineBlock("sql-schema", "nai.store:Store#workers", "", 0, 0), unit, Path("."))
    assert "CREATE TABLE workers" in out
    assert "CREATE TABLE projects" not in out and "CREATE TABLE remote_tasks" not in out
    import pytest
    with pytest.raises(DocsError, match="no such tables"):
        extract.generate(MachineBlock("sql-schema", "nai.store:Store#nope", "", 0, 0), unit, Path("."))
    with pytest.raises(DocsError, match="invalid table names"):
        extract.generate(MachineBlock("sql-schema", "nai.store:Store#a;drop", "", 0, 0), unit, Path("."))
