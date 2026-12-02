+++
format_version = 1
id = "nai.app.web"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:463fcddc3eebd5f42ed1299fb67b8a2d5908970c7b883f9c73e3677daadf23b3", doc = "sha256:8cd10bc58222d1b519f13c4ae8234c42d9f8cc56f26eafe43f6229bd58cb2daf" }
+++

# Web dashboard: design

After the Phase 3 split, `nai/web/app.py` holds the `create_app` factory and the historical re-exports:
it builds `WebSettings` (from arguments,
`WebSettings.from_env`, or a supplied settings object), a `FastAPI` app (`/api/docs`, `/static`), template
filters and one security middleware. That middleware handles bearer auth/cookie redirects, same-origin and
CSRF checks (reading the form and replaying the body for `Form(...)` binding), and sets CSP and
anti-framing headers. It then builds `AppContext` in `context.py` and registers route modules in a fixed
order: basic, projects, assets, api, settings, approvals, service, workers, tools, node_actions, controls.
FastAPI matches in registration order, so a new route belongs in its module's place.

`AppContext` closures open read-only `Store` connections for pages and the SSE poller; `enqueue_command`
opens a writable store only to append a command, and `save_intake_answers` writes the intake answers
synchronously so the redirect shows them. `runner_status` reads the SCH-9 `runner.json` heartbeat.
`helpers.py` holds `WebSettings`, sanitised Markdown rendering, SSE framing, workspace path confinement and
worker/tool row shaping; `metrics.py` derives deterministic token, time, success and retry aggregates. The
node editor page renders a unified diff against the last approved spec; saving recomputes project hashes.

Known gap: `node_edit_submit`, `node_mark_stale` and the `/nodes/{id}/language` route write through the
writable store directly instead of enqueueing commands, and `node_rerun_stage` enqueues without checking
that the node exists.
