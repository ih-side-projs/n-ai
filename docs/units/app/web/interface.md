+++
format_version = 1
id = "nai.app.web"
parent = "nai.app"
level = "component"
doc = "interface"
status = "unreviewed"
uses = ["nai.app.core.llm", "nai.app.docs", "nai.app.langs.base", "nai.app.service", "nai.app.store", "nai.app.tools"]
interface_source = "code"
hashes = { code = "sha256:2613224f7279ea8d0aeb1af1de07f019b247386ce96095a3f18868988e4fe3d2", doc = "sha256:ebe199df780cc84863882c4347942caee8d3d9fe38dad527342723a1b728e27e" }
+++

# Web dashboard: interface

Exposes `create_app` (and `WebSettings.from_env`) as the Python surface, the HTTP pages and the JSON API
below. It uses read-only store queries, the SCH-9 runner heartbeat, the llama-swap model client (`/health`,
`/v1/models`, `/running`, chat smoke tests), the language registry, the tool registry/sandbox and the
service control socket. Browser requests flow into route handlers; reads return HTML or JSON from the store,
writes append commands for the runner, and SSE polls the events table.

```nai-interface kind="http-routes" target="nai.web.app:create_app"
GET    /  -> projects_page
GET    /api/approvals  -> api_approvals
GET    /api/docs  -> swagger_ui_html
GET    /api/escalations  -> api_escalations
GET    /api/models  -> api_models
GET    /api/projects  -> api_projects
GET    /api/projects/{project_id}  -> api_project
GET    /api/projects/{project_id}/artifacts  -> api_artifacts
GET    /api/projects/{project_id}/artifacts/{artifact_id}  -> api_artifact
GET    /api/projects/{project_id}/files  -> api_files
GET    /api/projects/{project_id}/files/{relative_path:path}  -> api_file
GET    /api/projects/{project_id}/logs  -> api_logs
GET    /api/projects/{project_id}/logs/stream  -> api_log_stream
GET    /api/projects/{project_id}/metrics  -> api_metrics
GET    /api/projects/{project_id}/nodes/{node_id}  -> api_node
GET    /api/projects/{project_id}/phase  -> api_phase
GET    /api/runner  -> api_runner
GET    /api/service  -> api_service
GET    /api/tools  -> api_tools
GET    /api/workers  -> api_workers
GET    /approvals  -> approvals_page
GET    /auth  -> auth_page
POST   /auth  -> auth_submit
GET    /docs/oauth2-redirect  -> swagger_ui_redirect
GET    /escalations  -> escalations_page
GET    /healthz  -> healthz
GET    /models  -> models_page
POST   /models/profile  -> models_save_profile
POST   /models/smoke-test  -> models_smoke_test
GET    /openapi.json  -> openapi
GET    /projects  -> projects_page
POST   /projects/create  -> projects_create
GET    /projects/{project_id}  -> project_page
POST   /projects/{project_id}/archive  -> project_archive
GET    /projects/{project_id}/artifacts  -> artifacts_page
GET    /projects/{project_id}/artifacts/{artifact_id}  -> artifact_view
POST   /projects/{project_id}/control/cancel  -> control_cancel
POST   /projects/{project_id}/control/pause  -> control_pause
POST   /projects/{project_id}/control/reorder  -> control_reorder
POST   /projects/{project_id}/control/resume  -> control_resume
GET    /projects/{project_id}/files/{relative_path:path}  -> project_file
GET    /projects/{project_id}/impact  -> impact_page
POST   /projects/{project_id}/intake/answers  -> project_intake_answers
POST   /projects/{project_id}/intake/begin  -> project_intake_begin
GET    /projects/{project_id}/logs  -> logs_page
GET    /projects/{project_id}/metrics  -> metrics_page
GET    /projects/{project_id}/nodes/{node_id}  -> node_page
POST   /projects/{project_id}/nodes/{node_id}/approve  -> node_approve
GET    /projects/{project_id}/nodes/{node_id}/edit  -> node_edit_page
POST   /projects/{project_id}/nodes/{node_id}/edit  -> node_edit_submit
POST   /projects/{project_id}/nodes/{node_id}/language  -> node_language
POST   /projects/{project_id}/nodes/{node_id}/mark_stale  -> node_mark_stale
POST   /projects/{project_id}/nodes/{node_id}/reject  -> node_reject
POST   /projects/{project_id}/nodes/{node_id}/rerun_stage  -> node_rerun_stage
POST   /projects/{project_id}/nodes/{node_id}/retry  -> node_retry
GET    /projects/{project_id}/settings  -> project_settings_page
POST   /projects/{project_id}/settings  -> project_settings_save
POST   /projects/{project_id}/unarchive  -> project_unarchive
GET    /service  -> service_page
POST   /service/control  -> service_control
GET    /service/logs/{name}  -> service_logs
MOUNT  /static
GET    /tools  -> tools_page
POST   /tools/call  -> tools_call
GET    /workers  -> workers_page
```

```nai-interface kind="python-api" target="nai/web/app.py,nai/web/helpers.py::WebSettings,nai/web/server.py::main"
# nai/web/app.py
def create_app(database_path: str | Path | None=None, *, settings: WebSettings | None=None, llama_swap_url: str | None=None, llama_swap_key: str | None=None, runner_status_file: str | Path | None=None, bearer_token: str | None=None, event_poll_seconds: float=1.0) -> FastAPI: ...
    # Create the dashboard app. The web process only opens read-only Store connections.

# re-exports: ALLOWED_ATTRS, ALLOWED_TAGS, Any, AppContext, Counter, DESIGN, Depends, FastAPI, File, FileResponse, Form, Generator, HTMLResponse, HTTPException, IMPLEMENTATION, INFO_GATHERING, JSONResponse, Jinja2Templates, MARKDOWN, ModelServerClient, ModelServerError, PACKAGE_DIR, Path, RedirectResponse, Request, STATIC_DIR, StaticFiles, Store, StoreError, StreamingResponse, TEMPLATES_DIR, UploadFile, WebSettings, asyncio, bleach, build_app_context, build_project_metrics, dataclass, datetime, escape, filter_tree_to_phase, html, json, language_registry, language_support, mimetypes, mistune, new_csrf_token, next_step, node_phase, os, project_phase_summary, render_markdown, selection, sqlite3, time, timedelta, timezone, verify_bearer_or_cookie, verify_same_origin, verify_token

# nai/web/helpers.py::WebSettings
@dataclass(frozen=True)
class WebSettings:
    database_path: Path
    llama_swap_url: str | None
    llama_swap_key: str | None
    runner_status_file: Path | None
    bearer_token: str | None
    event_poll_seconds: float
    max_view_bytes: int
    output_roots: tuple[Path, ...]
    @classmethod
    def from_env(cls, database_path: str | Path | None=None) -> WebSettings: ...

# nai/web/server.py::main
def main(argv: list[str] | None=None) -> None: ...
```
