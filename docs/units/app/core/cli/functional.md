+++
format_version = 1
id = "nai.app.core.cli"
parent = "nai.app.core"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Command line and self-check"
code_paths = ["nai/__init__.py", "nai/__main__.py", "nai/cli.py", "nai/doctor.py", "nai/layout_cli.py", "nai/project_cli.py", "nai/langs_cli.py"]
hashes = { code = "sha256:44c0a870b1ba2c4327eed452510a051f142d2f0b49154d33097c946a7ba1ffb1", doc = "sha256:696c9068f353e713928b7dcc94b99a4ba3e901c4d773d2b2750d92d215f6a2ed" }
+++

# Command line and self-check

The `nai` command line, the registry of subsystem subcommands and the `nai doctor` integration checks.

`nai/cli.py` parses the v1 build options and dispatches a registered subcommand before argparse runs;
`nai/__init__.py` imports and registers the subsystem CLIs and records import failures for `doctor`. `doctor`
runs ordered checks and reports `OK`/`WARN`/`FAIL`. `layout_cli`, `project_cli` and `langs_cli` add `where`,
`relocate`, `project create`, `project import` (over `nai.docs.ingest`) and `languages`.

## Requirements

None at this level; the subcommands expose other units' behaviour.
