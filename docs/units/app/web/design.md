+++
format_version = 1
id = "nai.app.web"
parent = "nai.app"
level = "component"
doc = "design"
status = "unreviewed"
hashes = { code = "sha256:2613224f7279ea8d0aeb1af1de07f019b247386ce96095a3f18868988e4fe3d2", doc = "sha256:eaa60381414e181a01848b9848dbfa1f11459fa09ed95f5307ddf57f06ac3a7a" }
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
`mark_stale`, `rerun_stage`, `set_language`); the web checks only that the node exists. The
`/projects/{id}/impact` page is the one docs view: it loads the project's docs tree (or a `?rev=`
commit through `docs_at`/`load_files`), refuses a tree that does not validate, and renders
`nai.docs.impact.plan` with no request and no client, so it is read-only and never calls a model. Intake answers
are still saved directly (`save_intake_answers`), by design.
