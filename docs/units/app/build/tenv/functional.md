+++
format_version = 1
id = "nai.app.build.tenv"
parent = "nai.app.build"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Target environments"
code_paths = ["nai/build/tenv.py"]
hashes = { code = "sha256:50f107c99203277b6eb6efd90b6c7263f38578dd96d61faa88735755c61baa9c", doc = "sha256:93c2e43bffad1db5382992578ce790a165c6c102f0f30f8465070c934f501468" }
+++

# Target environments

Owns the pinned target environment: venv, warnings-as-errors, lint gate, API notes and stale-API tags.

It parses `target_env` settings and an optional lockfile into a `TargetEnv`, reuses a fingerprinted venv, runs adapter commands inside it, and scans output for stale uses of pinned packages.

## Requirements

- **TENV-1** `target_env` supplies the language, Python version, OS family, exact-pinned packages, lockfile, offline flag, wheelhouse, deprecation allowlist, lint rules, type checker and API-note cap; an unpinned package fails environment creation.
- **TENV-2** The runner rebuilds `.nai/venv` from the pins, installing offline from the wheelhouse when `offline` is set and using `--require-hashes` when every pin is hash-pinned; tests run with deprecation warnings as errors.
- **TENV-3** The lint gate runs `ruff check --select <rules>` (default `UP,B`) and mypy or pyright when installed; a non-zero exit fails verification and the first `lint_max_findings` (default 20) are kept.
- **TENV-4** Every context pack opens with `format_env_block`: language version, OS family, pinned packages and the rule to use only those.
- **TENV-5** `load_api_notes` includes `.nai/apinotes/<package>.md` for packages named by the node's spec or contract, up to `api_notes_max_tokens` (default 1500).
- **TENV-6** A failing output naming a pinned package in an import, attribute or deprecation error records a `stale_api` tag with the package on the job event.
- **TENV-7** `tests/build/test_tenv.py` covers all of the above offline, with a local wheelhouse.
