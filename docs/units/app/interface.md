+++
format_version = 1
id = "nai.app"
parent = "nai"
level = "application"
doc = "interface"
status = "unverified"
interface_source = "code"
hashes = { code = "sha256:f2e638def97c7b165692c51e1877ed4457fc64586a6a28adb3d0c9d1de0ca983", doc = "sha256:70bb786f2bba31a44c5216b227ad0568d143b5fd2aa1988a0264b05237e434de" }
+++

# nai package: interface

Entry points (`pyproject.toml` `[project.scripts]`): `nai` → `nai.cli:main`, `nai-web` →
`nai.web.server:main`, `nai-mcp` → `nai.tools.cli:mcp_main`, `nai-bench` → `nai.eval.cli:bench_main`,
`nai-service` → `nai.service.cli:service_main`, `nai-doctor` → `nai.doctor:main`, `nai-worker` →
`nai.remote.worker:worker_main`.

Configuration read: `nai.toml` or `$NAI_CONFIG`; environment `LLAMA_SWAP_URL`, `LLAMA_SWAP_KEY`,
`REASONER_MODEL`, `CODER_MODEL`, `NAI_DB_PATH`, `NAI_STATE_DIR`, `NAI_OUTPUT_ROOT`, `NAI_WEB_*`,
`NAI_DOCKER_IMAGE`, `NAI_SERVICE_*`, `NAI_REMOTE_*`. State written: `<state dir>` (default `.nai/`:
database, logs, runner health, locks, snapshots) and project directories under the output root.

Package data shipped in the wheel: prompts, templates and static files, schemas, migrations, knowledge
packs, vendored C/C++ headers and unit-docs templates.
