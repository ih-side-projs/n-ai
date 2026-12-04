+++
format_version = 1
id = "nai.app.langs.base"
parent = "nai.app.langs"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Adapter protocol, registry and support"
code_paths = ["nai/langs/base.py", "nai/langs/registry.py", "nai/langs/support.py", "nai/langs/selection.py", "nai/langs/probe.py", "nai/langs/_common.py", "nai/langs/knowledge/__init__.py"]
hashes = { code = "sha256:d8656599db675dcf3ade7172a07821eddd0832b6f636d0ed663ab207e08c943e", doc = "sha256:c12a79b4e6e15aa2200f72c94d9e4d508b8c1c28eadfcd7ac46f36c99b5be858" }
+++

# Adapter protocol, registry and support

Defines what a language adapter must provide and resolves which adapter builds each node.

`LanguageAdapter` is a runtime-checkable protocol of pure description: layout, stub and signature methods, command builders, environment and workspace hooks, remote recipes and result parsing, plus the normalized `Outcome`, `ParseResult`, `TestCase`, `Command` and `ToolCheck` types. The registry maps language ids to adapters; selection resolves the adapter for a node; support derives which languages are usable from adapter, knowledge pack and toolchain probe; the probe reports installed tool versions.

## Requirements

None at this level; adapter implementations own their language's behaviour.
