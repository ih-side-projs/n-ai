+++
format_version = 1
id = "nai.app.langs.base"
parent = "nai.app.langs"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:d8656599db675dcf3ade7172a07821eddd0832b6f636d0ed663ab207e08c943e", doc = "sha256:42a00fb0ffef6083a8d4384089a4e5a1501939d61e7c8de6c8594329dc57d02b" }
+++

# Adapter protocol, registry and support: design

`base.py` holds the result types and the `LanguageAdapter` protocol. The protocol spans layout (`package_name`, `module_import`, `source_rel`, `test_rel`, `entities_rel`, `normalize_test_path`, syntax check, protected/writable globs, snapshot ignore, cache dirs), stubs (`render_stub`, `validate_stub`, `extract_signatures`), commands, environment/workspace hooks, remote recipes and result parsing. Most protocol methods are pure description. `prepare_workspace` writes the build files an adapter owns, and `validate_stub`/`check_syntax` take callbacks or a toolchain probe because validation needs a compiler.

The two optional unit-docs hooks, `public_interface(source, symbol=None)` and `symbol_source(source, symbol)`, are documented in a comment rather than declared on the protocol, so `isinstance` checks pass for adapters without them; callers use `getattr`. Python implements them through `nai/langs/pyinterface.py`.

`registry.py` registers by `id`, defaults `get(None)` to Python, and has a strict `language_for` that rejects an undecided language. `selection.py` resolves a node's language in four steps and walks ancestors cycle-safely; `application_of` finds the nearest application node. `support.py` computes `SupportStatus` from adapter + complete knowledge pack + declared toolchain, with the e2e fixture as a repository-only criterion. `probe.py` resolves each `ToolCheck`'s binary (and fallbacks) and runs its version command through a `LocalTarget`.

`knowledge/__init__.py` loads the six capped sections and maps a job kind to the sections it receives. `_common.py` holds the compiled-language helpers (identifier casing, contract traversal, structural bracket check, missing-module build detection).
