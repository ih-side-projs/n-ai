+++
format_version = 1
id = "nai.app.web"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:cda0364561bac26d536c67c8f7949621cd30d07087ff8bd8e5094e595d778053", doc = "sha256:b67789e90468fa2eb0ba832f44d0c633c42c973e4a2eabef693e0a26549d82b6" }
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
node editor page renders a unified diff against the doc text recorded with the last component-spec approval;
saving enqueues `edit_doc`.

Node edits, mark-stale, rerun-stage and language changes all enqueue runner commands (`edit_doc`,
`mark_stale`, `rerun_stage`, `set_language`); the web checks only that the node exists. Intake answers
are still saved directly (`save_intake_answers`), by design.
