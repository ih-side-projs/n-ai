+++
format_version = 1
id = "nai.app.langs.python"
parent = "nai.app.langs"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:a7344ae91f5f64e7c22b85c9b90859aec61e7964945b0d210288edbb5fd3acb6", doc = "sha256:d9a84f25d24c7febf24db155d415c85c8b7e85569a1829e1b8a9dac07f459ad5" }
+++

# Python adapter: design

Layout is owned by `nai.layout`: source `src/<pkg>/<module>.py`, tests `tests/test_<module>.py`, shared entities in `src/<pkg>/entities.py`. `writable_globs` allows the module file and its own subpackage; `protected_globs` protects tests, `.nai`, the entity file and pytest configuration files (`conftest.py`, `pytest.ini`, `pyproject.toml`, `setup.cfg`, `tox.ini`).

Stubs come from `nai.build.stubs`: dataclasses for shared entities, one function per `provides` entry, all raising `NotImplementedError`; `validate_stub` imports the generated module in the target venv. `extract_signatures` returns AST-rendered signatures and docstrings without bodies. `allow`, `needs_target_env` is true, so the handlers create the pinned venv and wrap commands with the warnings-as-errors policy.

Commands: setup creates the venv and installs pins; build is `python -m compileall -q src`; tests are `pytest -q <paths>`; lint is `ruff check --select <rules>`. `parse_result` classifies the marker `NotImplementedError`, a missing module, a syntax error and zero-test output; `stub_failure_is_valid` accepts only the marker or, for integration, the exact missing wiring module. `remote_recipe` maps test jobs to `verify`.

`nai/langs/pyinterface.py` provides the optional hooks: `public_interface` renders public names, signatures and first docstring lines, and `_reexports`; `symbol_source` returns the exact decorated source of a `Class` or `Class.method`.
