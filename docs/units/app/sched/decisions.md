+++
format_version = 1
id = "nai.app.sched"
parent = "nai.app"
level = "component"
doc = "decisions"
status = "unreviewed"
hashes = { code = "sha256:01cc6c068c53e3dc6a63b8a1dcd48afff242cf0fc95afb3cc2c3416041ce04fb", doc = "sha256:48767931cc63b52528ece5963b5b5514207da1dc3159cf64910dc1821b37405e" }
+++

# Scheduler and runner: decisions

- **DEC-sched-1** (2026-11-29) Batching is keyed by resolved model id, not `model_role`, so two roles sharing one model never count as a swap and two projects with different profiles do.
- **DEC-sched-2** (2026-11-29) A requeued job carries `input_ref.requeued`, so a restart or transient failure does not burn another node attempt.
- **DEC-sched-3** (2026-11-29) Waiting for a capable worker and worker infrastructure failures requeue without counting an attempt, bounded by `remote_infra_retries`.
