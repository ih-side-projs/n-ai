+++
format_version = 1
id = "nai.app.core.cli"
parent = "nai.app.core"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:31dabd76608caccab4276a1106df38925b823eaeb027bc44f13a167b75943e71", doc = "sha256:98ea73b3941078518908e7cf540299782bc73f09fbd1a528943b4efef4ed2cd3" }
+++

# Command line and self-check: design

`register_subcommand` fills `SUBCOMMANDS`; `main` checks `argv[0]` against it before parsing, so a
subcommand owns its own argv. `build_parser` leaves the model and config options default `None` so the
config precedence (explicit flag, environment, TOML, built-in profile) applies afterwards. `main` runs
`--doctor` through `nai.doctor.main`, prints `--list-models`, reads the spec from a file or stdin, copies
sibling `SPEC-*.md` files into the workspace, resolves `--output-dir` through `paths` and `layout`, and
exits 0 for `success`, 1 otherwise, 130 on interrupt after saving state.

`nai/__init__.py` registers `service`, `mcp`, `bench`, `doctor`, `where`, `relocate`, `project`, `languages`,
`worker`, `remote` and `docs`; a failed import group is recorded in `_SUBCOMMAND_IMPORT_ERRORS` rather than
hidden.

`doctor.py` builds its check list with `_build_checks`, binding `--strict`, `--offline` and `--worker`;
`run_checks` contains a crashing check as a failed `CheckResult`. Warnings (`models`,
`language-toolchains`, stale docs) keep the exit code 0 unless `--strict`. `check_unit_docs` is advisory when
the repository has no docs tree. `layout_cli`/`project_cli`/`langs_cli` are small argparse front ends over
the store, layout helpers, `langs.registry` and `langs.probe`.
