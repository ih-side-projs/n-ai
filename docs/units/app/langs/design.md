+++
format_version = 1
id = "nai.app.langs"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:fecd1b903b8c5b81c615688c2d0533e6f1362eb428c0d3af3e9b0903117f0b76", doc = "sha256:8250b95af4bc0a59288fed2bf8d62043c46070cc8d2458c69ddf80c816c9debc" }
+++

# Language adapters: design

`nai/langs/__init__.py` imports the adapters and calls `registry.register` for each. Registration by `id` is replacement, so a plugin or test can swap an adapter. `registry.get` defaults to Python when the id is `None`; `registry.language_for` is strict and raises `UnknownLanguageError` when the project has no decided language (an empty `settings.language`).

The adapter protocol (`nai/langs/base.py::LanguageAdapter`) describes decisions: layout paths, stub rendering and signature extraction, command construction, environment/workspace hooks, remote recipes and result parsing. An adapter may also write the build files it owns in `prepare_workspace`, and `validate_stub`/`check_syntax` receive callbacks and a workspace root rather than running commands themselves. Two optional hooks, `public_interface` and `symbol_source`, are deliberately not protocol members so `isinstance` checks keep working; callers use `getattr`. Python implements both in `nai/langs/pyinterface.py`; other adapters fall back to `extract_signatures` and whole files.

Selection (`selection.py`) resolves per node in order: the node's own `settings.language`, the nearest `application` ancestor, the project language, then a registered language named by the nearest frozen contract. Support (`support.py`) is derived, not listed: adapter + complete knowledge pack + declared toolchain probe, with the CI e2e fixture as a fourth, repository-only criterion.

Sub-components: `base` (protocol, registry, selection, support, probe, compiled-language helpers, knowledge loader) and one adapter per language. Each adapter owns its language's layout, stub syntax, toolchain commands, output parsing, platform import rules and remote recipes.
