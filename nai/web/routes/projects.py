"""Project listing, creation, intake, phase and page routes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse

from nai.docs import gitsafe, impact
from nai.docs import tree as docs_tree
from nai.docs.model import DocsError
from nai.store import Store, StoreError

from ...langs import registry as language_registry
from ...langs import selection
from ...langs import support as language_support
from ...workflow import (
    DESIGN,
    IMPLEMENTATION,
    INFO_GATHERING,
    filter_tree_to_phase,
    node_phase,
)
from ..context import AppContext
from ..helpers import _language_options, _read_events, render_markdown
from ..metrics import build_project_metrics


def register(app, ctx: AppContext) -> None:
    settings = ctx.settings
    render = ctx.render
    get_store = ctx.get_store
    project_or_404 = ctx.project_or_404
    node_or_404 = ctx.node_or_404
    runner_status = ctx.runner_status
    project_tree = ctx.project_tree
    project_summary = ctx.project_summary
    node_page_data = ctx.node_page_data
    _enqueue_command = ctx.enqueue_command
    _save_intake_answers = ctx.save_intake_answers
    _writable_store = ctx.writable_store
    _read_store = ctx.read_store

    @app.get("/", response_class=HTMLResponse)
    @app.get("/projects", response_class=HTMLResponse)
    def projects_page(request: Request, show_archived: str | None = None,
                      store: Store = Depends(get_store)):
        show = str(show_archived or "").lower() in {"1", "true", "yes"}
        all_projects = store.list_projects()
        archived_count = sum(1 for p in all_projects if p.get("status") == "archived")
        visible = all_projects if show else [p for p in all_projects if p.get("status") != "archived"]
        projects = [project_summary(store, p) for p in visible]
        return render(request, "projects.html", {
            "projects": projects,
            "archived_count": archived_count,
            "show_archived": show,
            "output_roots": [str(path) for path in settings.output_roots],
            "languages": _language_options(),
            "active_page": "projects",
        })

    @app.post("/projects/{project_id}/archive")
    async def project_archive(project_id: str):
        _enqueue_command(project_id, "archive")
        return RedirectResponse(url="/projects", status_code=303)

    @app.post("/projects/{project_id}/unarchive")
    async def project_unarchive(project_id: str):
        _enqueue_command(project_id, "unarchive")
        return RedirectResponse(url="/projects", status_code=303)

    @app.post("/projects/create")
    async def projects_create(
        request: Request,
        name: str = Form(...),
        brief: str = Form(""),
        language: str = Form(""),
        interface_type: str = Form(""),
        target_users: str = Form(""),
        core_workflows: str = Form(""),
        non_goals: str = Form(""),
        runtime_deployment: str = Form(""),
        stack_libraries: str = Form(""),
        accessibility_security: str = Form(""),
        testing_expectations: str = Form(""),
        output_root: str = Form(""),
        spec_file: UploadFile | None = File(None),
    ):
        """Create a project with structured Info Gathering guardrails."""
        name = name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="Project name is required")
        if not settings.database_path.is_file():
            raise HTTPException(status_code=503, detail="N-AI database not found")
        uploaded_spec = ""
        if spec_file is not None and spec_file.filename:
            raw = await spec_file.read(2_000_001)
            if len(raw) > 2_000_000:
                raise HTTPException(status_code=413, detail="Spec file exceeds 2 MB")
            decoded = raw.decode("utf-8", errors="replace")
            uploaded_spec = decoded if decoded.strip() else ""
        description = brief.strip() or (uploaded_spec.strip()[:500] if uploaded_spec else "")
        raw_language = (language or "").strip()
        if raw_language:
            try:
                selected_language = language_support.require_supported(raw_language)
            except language_registry.UnknownLanguageError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            adapter = language_registry.get(selected_language)
            language_id, stack_hint = adapter.id, adapter.stack_hint
        else:
            # No language chosen: the spec model decides, per application when the
            # project turns out to have more than one.
            language_id, stack_hint = "", ""
        guardrails = {
            "description": description,
            "source": "uploaded-spec" if uploaded_spec else "dialog",
            "language": stack_hint,
            "interface_type": interface_type.strip(),
            "target_users": target_users.strip(),
            "core_workflows": core_workflows.strip(),
            "non_goals": non_goals.strip(),
            "runtime_deployment": runtime_deployment.strip(),
            "stack_libraries": stack_libraries.strip(),
            "accessibility_security": accessibility_security.strip(),
            "testing_expectations": testing_expectations.strip(),
        }
        project_settings: dict[str, Any] = {
            "language": language_id,
            "intake": guardrails,
            "intake_complete": False,
            "intake_waiting": False,
        }
        if stack_hint:
            project_settings["target_env"] = {"language": stack_hint}
        if uploaded_spec:
            project_settings["intake_complete"] = True
            project_settings["clarified"] = True
        selected_root: Path | None = None
        if output_root.strip():
            candidate = Path(output_root).expanduser().resolve()
            allowed = [Path(item).expanduser().resolve() for item in settings.output_roots]
            if not any(candidate == root or root in candidate.parents for root in allowed):
                raise HTTPException(status_code=400, detail="output root is not allowed")
            selected_root = candidate
        elif settings.output_roots:
            selected_root = settings.output_roots[0]
        store = Store(settings.database_path, read_only=False)
        try:
            try:
                pid = store.create_project(
                    name, description, settings=project_settings, output_root=selected_root,
                )
            except (ValueError, StoreError) as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            root_id = store.create_node(
                pid, "root", "project",
                objective=description or f"Root specification for {name}",
                spec_text=uploaded_spec or description,
            )
            if uploaded_spec:
                store.add_artifact(pid, "spec", uploaded_spec, node_id=root_id,
                                   filename=spec_file.filename or "SPEC.md")
                store.record_event(pid, "project.spec_uploaded",
                                   f"Existing spec uploaded for '{name}'", level="info")
            store.record_event(pid, "project.created_via_web", f"Project '{name}' created from the dashboard", level="info")
        finally:
            store.close()
        return RedirectResponse(url=f"/projects/{pid}", status_code=303)

    @app.post("/projects/{project_id}/intake/answers")
    async def project_intake_answers(project_id: str, request: Request):
        form = getattr(request.state, "parsed_form", None) or await request.form()
        answers = {
            key[2:]: str(value).strip()
            for key, value in form.multi_items()
            if key.startswith("q_") and str(value).strip()
        }
        # Persist synchronously so the redirect already shows "submitted"; the
        # queued command only wakes the runner (and is idempotent).
        _save_intake_answers(project_id, answers)
        _enqueue_command(project_id, "answer_intake", payload={"answers": answers})
        return RedirectResponse(url=f"/projects/{project_id}", status_code=303)

    @app.post("/projects/{project_id}/nodes/{node_id}/language")
    async def node_language(project_id: str, node_id: str, language: str = Form("")):
        """Choose (or clear) the language of an application spec (validated here, applied by the runner)."""
        store = _read_store()
        try:
            _project, node = node_or_404(store, project_id, node_id)
            if str(node.get("kind") or "") != "application":
                raise HTTPException(
                    status_code=400, detail="only application specs have their own language"
                )
            raw = (language or "").strip()
            if raw:
                try:
                    raw = language_support.require_supported(raw)
                except language_registry.UnknownLanguageError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            store.close()
        # STO-3: the web never writes node settings; the runner's set_language command does.
        _enqueue_command(project_id, "set_language", node_id, {"language": raw})
        return RedirectResponse(url=f"/projects/{project_id}/nodes/{node_id}", status_code=303)

    @app.post("/projects/{project_id}/intake/begin")
    async def project_intake_begin(project_id: str):
        _enqueue_command(project_id, "begin_design")
        return RedirectResponse(url=f"/projects/{project_id}", status_code=303)

    @app.get("/projects/{project_id}", response_class=HTMLResponse)
    def project_page(project_id: str, request: Request, phase: str | None = None,
                     store: Store = Depends(get_store)):
        project = project_summary(store, project_or_404(store, project_id))
        tree = project_tree(store, project_id)
        # Named workflow phase view: design (specs/approvals) or implementation
        # (code/tests/integration). "all" (default) keeps both visible.
        selected_phase = phase if phase in (INFO_GATHERING, DESIGN, IMPLEMENTATION) else "all"
        if selected_phase in (DESIGN, IMPLEMENTATION):
            tree = filter_tree_to_phase(tree, selected_phase, project.get("per_node"))
        return render(request, "project.html", {"project": project, "tree": tree,
                      "runner": runner_status(), "active_page": "projects",
                      "selected_phase": selected_phase,
                      "phase_constants": {
                          "info_gathering": INFO_GATHERING,
                          "design": DESIGN,
                          "implementation": IMPLEMENTATION,
                      }})

    @app.get("/projects/{project_id}/nodes/{node_id}", response_class=HTMLResponse)
    def node_page(project_id: str, node_id: str, request: Request, store: Store = Depends(get_store)):
        project, node = node_or_404(store, project_id, node_id)
        data = node_page_data(store, project_id, node)
        node_phase_value = node_phase(node, data.get("jobs"))
        application = selection.application_of(store, node) if node.get("kind") == "application" else None
        return render(request, "node.html", {"project": project, "node": node, **data,
                      "spec_html": render_markdown(node.get("spec_text") or ""),
                      "phase": node_phase_value,
                      "phase_label": "Design" if node_phase_value == DESIGN else "Implementation",
                      "languages": _language_options(),
                      "application": application,
                      "active_page": "projects"})

    @app.get("/projects/{project_id}/logs", response_class=HTMLResponse)
    def logs_page(project_id: str, request: Request, job_id: str | None = None, store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        jobs = store.list_jobs(project_id, limit=10000)
        if job_id and not any(j["id"] == job_id for j in jobs):
            raise HTTPException(status_code=404, detail="Job not found")
        events = _read_events(store, project_id, job_id=job_id, limit=100)
        return render(request, "logs.html", {"project": project, "jobs": jobs, "selected_job": job_id,
                      "events": events, "active_page": "logs"})

    @app.get("/projects/{project_id}/metrics", response_class=HTMLResponse)
    def metrics_page(project_id: str, request: Request, store: Store = Depends(get_store)):
        project = project_or_404(store, project_id)
        metrics = build_project_metrics(store, project)
        return render(request, "metrics.html", {"project": project, "metrics": metrics, "active_page": "metrics"})

    @app.get("/projects/{project_id}/impact", response_class=HTMLResponse)
    def impact_page(project_id: str, request: Request, rev: str | None = None,
                    store: Store = Depends(get_store)):
        """Read-only change-impact report for the project's unit docs (design section 10)."""
        project = project_or_404(store, project_id)
        report = None
        error = None
        location = impact.docs_location(project)
        if location is None:
            error = "This project has no unit docs on disk."
        else:
            docs_repo, docs_root = location
            if not docs_root.is_dir():
                error = "This project has no unit docs on disk."
            else:
                try:
                    if rev:
                        selected = gitsafe.resolve_revision(docs_repo, rev)
                        relative = (docs_root.relative_to(docs_repo).as_posix()
                                    if docs_root != docs_repo else "")
                        loaded = docs_tree.load_files(
                            docs_repo, docs_root, gitsafe.docs_at(docs_repo, selected, relative))
                        target = rev
                    else:
                        loaded = docs_tree.load(docs_repo, docs_root)
                        target = "working tree"
                    findings = [f for f in loaded.findings if f.level == "error"]
                    if loaded.root_id is None or findings:
                        detail = "; ".join(f"{f.where}: {f.message}" for f in findings[:20])
                        error = f"The docs at {target} do not validate; run `nai docs check` there."
                        if detail:
                            error = f"{error} {detail}"
                    else:
                        # No request/client: the dashboard never calls a model.
                        report = impact.plan(loaded, store, project, target=target)
                except DocsError as exc:
                    error = str(exc)
                except (OSError, ValueError) as exc:
                    error = f"{type(exc).__name__}: {exc}"
        return render(request, "impact.html", {"project": project, "report": report, "error": error,
                      "rev": rev, "active_page": "impact"})
