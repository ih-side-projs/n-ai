+++
format_version = 1
id = "nai.app.langs.python"
parent = "nai.app.langs"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Python adapter"
code_paths = ["nai/langs/python.py", "nai/langs/pyinterface.py", "nai/langs/knowledge/python/*.md"]
hashes = { code = "sha256:a7344ae91f5f64e7c22b85c9b90859aec61e7964945b0d210288edbb5fd3acb6", doc = "sha256:596e539af88f91d869578d09950e95e353da312e9bc8047aed53e67515762536" }
+++

# Python adapter

The Python adapter, plus the AST-based public-interface and symbol extraction the unit-docs tooling uses.

It places code under `src/<package>/<module>.py` and tests under `tests/test_<module>.py`, delegates contract stubs and signature extraction to `nai.build.stubs` and environment handling to `nai.build.tenv`, and uses pytest and Ruff. `pyinterface` emits public signatures and exact symbol source for docs without importing or executing the code. Its knowledge pack covers Python spec, stub, test, implementation, pitfalls and compile-error guidance.

## Requirements

None; Python-specific behaviour lives in the adapter and is exercised by `tests/langs` and `tests/e2e`.
