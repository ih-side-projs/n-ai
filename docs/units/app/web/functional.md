+++
format_version = 1
id = "nai.app.web"
parent = "nai.app"
level = "component"
doc = "functional"
status = "unreviewed"
title = "Web dashboard"
code_paths = ["nai/web/**/*.py", "nai/workflow.py", "nai/web/templates/*.html", "nai/web/static/*"]
hashes = { code = "sha256:cda0364561bac26d536c67c8f7949621cd30d07087ff8bd8e5094e595d778053", doc = "sha256:71f027e58cd6f88db8e1c3d35833cfa52917119f01685ea85f0392cb9d846a3c" }
+++

# Web dashboard

Server-rendered FastAPI dashboard for projects, approvals, logs, metrics, tools, models and service control.

Reads store state read-only and enqueues POSTs as runner commands; pages and `/api` show trees, specs,
approvals and metrics.

## Requirements

- **WEB-1** Project list shows status counts, progress, current job and a New Project dialog.
- **WEB-2** Project page shows a phase-filtered tree, counts, budget and runner state.
- **WEB-3** Node page shows spec, contract, traceability, jobs, artifacts and approve/reject.
- **WEB-4** Approvals inbox lists awaiting-approval nodes with approve/reject.
- **WEB-5** Logs page and SSE stream replay stored events and poll new ones.
- **WEB-6** Metrics page reports tokens, wall time, success rate, retries and trends.
- **WEB-7** Tools page lists registry tools; try-it runs in a registered-workspace sandbox.
- **WEB-8** Models page shows profiles and server status and runs a smoke test.
- **WEB-9** Artifacts browser lists artifacts and files with preview/download.
- **WEB-10** Pause, resume, cancel, archive and reorder enqueue commands; archived projects hide.
- **WEB-11** Escalations inbox lists escalated, failed and blocked nodes with retry/mark-stale.
- **WEB-12** Settings edits X9 limits, budget, tests, backup and language; profiles are on `/models`.
- **WEB-13** State changes are POST-only with CSRF and same-origin checks; remote binds need a token.
- **WEB-14** Pages use a viewport meta and local CSS/JS only.
- **WEB-15** `/api/...` endpoints mirror the project, node, log, metric, model and tool page data.
