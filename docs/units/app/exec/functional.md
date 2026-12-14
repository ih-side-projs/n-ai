+++
format_version = 1
id = "nai.app.exec"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Command execution"
code_paths = ["nai/exec/*.py"]
hashes = { code = "sha256:cd29a8c8434d5432a56df6699f038dce3248166c108d2e8ecccf4290caf0c90e", doc = "sha256:4e4ee391842ed611c72c4f86657dd72da229aca0511755c6ae17e7a39254563c" }
+++

# Command execution

The single execution seam through which every command N-AI runs is spawned and observed.

Takes argv, a working directory and environment overrides; returns a `RunResult` with exit code, capped
output, duration, timeout/cancel flags and notes. `make_target` chooses `LocalTarget` (host process
group) or `DockerTarget` (named container), and both scrub the environment, apply resource limits, split
`setup`/`run` network phases and support real cancellation. Adapters and the runner supply the commands;
this unit only runs them safely.

## Requirements

No requirement IDs in this unit: the execution seam is described here and in `design.md`.
