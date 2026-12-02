+++
format_version = 1
id = "nai.app.core.cli"
parent = "nai.app.core"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Command line and self-check"
code_paths = ["nai/__init__.py", "nai/__main__.py", "nai/cli.py", "nai/doctor.py", "nai/layout_cli.py", "nai/project_cli.py", "nai/langs_cli.py"]
hashes = { code = "sha256:31dabd76608caccab4276a1106df38925b823eaeb027bc44f13a167b75943e71", doc = "sha256:cfe5e24975daade1e900f4916fa2f8d58e56d926c6596ff6d27f5eade59f1606" }
+++

# Command line and self-check

The `nai` command line, the registry of subsystem subcommands and the `nai doctor` integration checks.

`nai/cli.py` parses the v1 build options and dispatches a registered subcommand before argparse runs;
`nai/__init__.py` imports and registers the subsystem CLIs and records import failures for `doctor`. `doctor`
runs ordered checks and reports `OK`/`WARN`/`FAIL`. `layout_cli`, `project_cli` and `langs_cli` add `where`,
`relocate`, `project create` and `languages`.

## Requirements

None at this level; the subcommands expose other units' behaviour.
