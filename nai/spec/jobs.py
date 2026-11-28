"""SS-SPEC job handlers executed by the WP3 scheduler (SPEC-1..9)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import layout, manifest, paths
from ..langs import registry as language_registry
from ..langs import selection
from ..langs import support as language_support
from .checkers import check_interfaces, lint_spec
from .prompts import (
    CHECK_INTERFACES,
    CLARIFY,
    COMPONENT_SPEC,
    DECOMPOSE,
    INTAKE,
    INTERFACES,
    RECONCILE,
    SELECT_MAP,
    get_prompt,
)
from .schemas import (
    CHECK_INTERFACES_SCHEMA,
    CLARIFY_SCHEMA,
    COMPONENT_SPEC_SCHEMA,
    DECOMPOSE_SCHEMA,
    INTAKE_SCHEMA,
    INTERFACES_SCHEMA,
    RECONCILE_SCHEMA,
    SELECT_MAP_SCHEMA,
)


def _make_job_result(ok: bool, **kwargs: Any) -> Any:
    try:
        from nai.sched import JobResult
        return JobResult.success(**kwargs) if ok else JobResult.failure(kwargs.pop("error", "failed"), **kwargs)
    except Exception:
        return {"ok": ok, **kwargs}

def ensure_component_children(store: Any, project_id: str, root_id: str,
                              component_map: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Create missing child nodes from a component map, resolving names to node IDs.

    Existing nodes are never modified or re-created. Returns `(created_ids,
    unresolved_names)`; unresolved components need a corrected component map.
    """
    components = list(component_map.get("components") or [])
    existing = store.list_nodes(project_id, parent_id=root_id) or []
    by_name = {str(n.get("name")): str(n["id"]) for n in existing if n.get("name")}
    created: list[str] = []
    pending = [c for c in components if str(c.get("name") or "") and str(c.get("name")) not in by_name]

    for _ in range(len(pending) + 1):
        deferred = []
        progress = False
        for component in pending:
            name = str(component.get("name") or "")
            dep_ids = []
            unresolved = False
            for dep in component.get("depends_on") or []:
                dep_name = dep["name"] if isinstance(dep, dict) else dep
                node_id = by_name.get(str(dep_name))
                if not node_id:
                    unresolved = True
                    break
                dep_ids.append(node_id)
            if unresolved:
                deferred.append(component)
                continue
            node_id = store.create_node(
                project_id, name, "component",
                parent_id=root_id,
                objective=str(component.get("objective") or ""),
                depends_on=tuple(dep_ids),
            )
            by_name[name] = str(node_id)
            created.append(str(node_id))
            progress = True
        pending = deferred
        if not pending or not progress:
            break
    return created, [str(c.get("name")) for c in pending]


def _workspace_root(ctx: Any) -> Path:
    if ctx.ws is not None and getattr(ctx.ws, "root", None) is not None:
        return Path(ctx.ws.root)
    wp = (ctx.project or {}).get("workspace_path")
    if not wp:
        raise RuntimeError("Project has no workspace_path configured")
    return Path(wp)

def _guard_manifest(ctx: Any, ws_root: Path) -> Any | None:
    force = bool((ctx.job.get("input_ref") or {}).get("force_manifest"))
    mismatches = manifest.detect_hand_edits(ctx.store, ctx.project, force=force)
    if mismatches and not force:
        details = ", ".join(f"{m.relpath} ({m.reason})" for m in mismatches[:5])
        return _make_job_result(False, error=f"hand edit detected: {details}")
    return None


def _spec_dir(ws_root: Path, node: dict[str, Any]) -> Path:
    return layout.node_dir(ws_root, str(node.get("path") or ""))

def _read_spec_file(ws_root: Path, node: dict[str, Any]) -> str:
    path = layout.spec_path(ws_root, str(node.get("path") or ""))
    return path.read_text(encoding="utf-8") if path.is_file() else ""

def _write_spec_file(ws_root: Path, node: dict[str, Any], content: str) -> Path:
    path = layout.spec_path(ws_root, str(node.get("path") or ""))
    paths.write_atomic(path, content, root=ws_root)
    try:
        manifest.record(
            ws_root, layout.relative_to_root(ws_root, path),
            node_id=node["id"], stage="spec", content=content,
        )
    except (OSError, ValueError):
        pass
    return path

def _write_contract(ws_root: Path, node: dict[str, Any], contract: dict[str, Any]) -> Path:
    text = json.dumps(contract, indent=2, sort_keys=True)
    path = layout.node_dir(ws_root, str(node.get("path") or "")) / "interfaces.json"
    paths.write_atomic(path, text, root=ws_root)
    # The root contract is also the canonical project-level contract.json.
    if node.get("parent_id") is None:
        root_path = layout.contract_path(ws_root)
        paths.write_atomic(root_path, text, root=ws_root)
        try:
            manifest.record(
                ws_root, layout.relative_to_root(ws_root, root_path),
                node_id=node["id"], stage="contract", content=text,
            )
        except (OSError, ValueError):
            pass
    try:
        manifest.record(
            ws_root, layout.relative_to_root(ws_root, path),
            node_id=node["id"], stage="contract", content=text,
        )
    except (OSError, ValueError):
        pass
    return path

def _get_parent_contract(ctx: Any, node: dict[str, Any]) -> dict[str, Any] | None:
    pid = node.get("parent_id")
    if not pid:
        return node.get("contract")
    parent = ctx.store.get_node(pid)
    return parent.get("contract") if parent else None

def _get_siblings(ctx: Any, node: dict[str, Any]) -> list[dict[str, Any]]:
    pid = node.get("parent_id")
    return ctx.store.list_nodes(ctx.project["id"], parent_id=pid) or []

def _normalise_contract_language(
    contract: dict[str, Any],
    project: dict[str, Any],
    node: dict[str, Any] | None = None,
    store: Any | None = None,
) -> str | None:
    """Align ``contract.language`` with the selected language.

    When the owner fixed a language (project or application) the contract must
    match it; the value the model declared is returned so the caller can log it.
    When nothing is fixed yet, the model's choice *becomes* the decision and is
    persisted (to the application node, or to the project for a single
    application), which is how "let the model decide" is recorded.
    """
    from ..langs import selection

    declared = str(contract.get("language") or "").strip().lower()
    selected = selection.language_id_for_node(project, node, store)
    if selected:
        if declared and declared != selected:
            contract["language"] = selected
            return declared
        contract["language"] = selected
        return None
    if declared and language_registry.is_registered(declared):
        contract["language"] = declared
        _persist_language(project, node, store, declared)
    return None


def _persist_language(project: dict[str, Any], node: dict[str, Any] | None, store: Any | None, language_id: str) -> None:
    """Record the model's language choice where the build will read it."""
    if store is None:
        return
    try:
        adapter = language_registry.get(language_id)
    except language_registry.UnknownLanguageError:
        return
    node = node or {}
    if str(node.get("kind") or "") == "application":
        settings = dict(node.get("settings") or {})
        settings["language"] = adapter.id
        store.update_node_settings(node["id"], settings)
        return
    settings = dict(project.get("settings") or {})
    if not str(settings.get("language") or "").strip():
        settings["language"] = adapter.id
        target_env = dict(settings.get("target_env") or {})
        target_env["language"] = adapter.stack_hint
        settings["target_env"] = target_env
        store.update_project(project["id"], settings=settings)
        project["settings"] = settings


def _target_stack(project: dict[str, Any], node: dict[str, Any] | None = None, store: Any | None = None) -> str:
    """Target stack string for prompts: explicit setting first, else the adapter's hint.

    Returns a neutral instruction when nobody has chosen a language yet, so the
    model picks one from the supported list instead of inheriting a Python
    assumption.
    """
    from ..langs import selection

    settings = (project.get("settings") or {}) if isinstance(project, dict) else {}
    target_env = settings.get("target_env")
    configured = str((target_env or {}).get("language") or "").strip() if isinstance(target_env, dict) else ""
    if configured:
        return configured
    language_id = selection.language_id_for_node(project, node, store)
    if language_id:
        try:
            return language_registry.get(language_id).stack_hint
        except language_registry.UnknownLanguageError:
            return language_id
    return (
        "not chosen yet — select the most appropriate supported language for this "
        "application and record it as the contract's \"language\""
    )


def _language_context(project: dict[str, Any]) -> str:
    """Owner-authored text that may name a language (brief, intake, stack hint)."""
    settings = project.get("settings") or {}
    intake = settings.get("intake") or {}
    target_env = settings.get("target_env")
    parts = [
        str(project.get("brief") or ""),
        str(settings.get("intake_refined_brief") or ""),
        str(intake.get("language") or ""),
        str(intake.get("stack_libraries") or ""),
        str(target_env.get("language") or "") if isinstance(target_env, dict) else "",
    ]
    return "\n".join(part for part in parts if part)


def _call_structured(ctx: Any, prompt_name: str, payload: dict[str, Any], schema: dict[str, Any], tag: str, meta: dict[str, Any] | None = None, max_repairs: int = 3) -> dict[str, Any]:
    from .structured import StructuredOutputError, call_structured_json
    prompt = get_prompt(prompt_name)
    # The supported list is injected at call time so a new adapter never needs a
    # prompt edit, and the model can never invent a language (SS-LANGS).
    system = f"{prompt.text}\n\n{language_support.supported_languages_block()}"
    messages = [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, indent=2)}]
    try:
        return call_structured_json(ctx.client, "reasoner", messages, schema, tag=tag, meta={"job_id": ctx.job["id"], "prompts": [prompt.id], **(meta or {})}, max_repairs=max_repairs)
    except StructuredOutputError as exc:
        raise RuntimeError(f"Structured output failed after {max_repairs} repairs: {exc}") from exc

def _size_limits(ctx: Any) -> dict[str, Any]:
    """X9 size limits: project settings > NAI config > spec defaults.

    D2 candidate counts (3 at root, 1 elsewhere) are separate from the X9
    ``max_components_per_level`` default of 7. Both are read from config.
    """
    try:
        from ..config import load_config
        defaults = load_config().limits.to_dict()
    except Exception:
        defaults = {
            "max_requirements_per_component": 8,
            "max_public_functions_per_component": 10,
            "max_components_per_level": 7,
            "max_depth": 4,
            "candidates_root": 3,
            "candidates_nonroot": 1,
        }
    settings = (getattr(ctx, "project", None) or {}).get("settings") or {}
    overrides = {k: v for k, v in settings.items() if k in defaults}
    return {**defaults, **overrides}


MAX_REPAIR_ROUNDS = 3

def _round(ctx: Any) -> int:
    return int((ctx.job.get("input_ref") or {}).get("round", 0))


def _requeue(ctx: Any, kind: str, rounds: int, **kwargs: Any) -> Any:
    if rounds >= MAX_REPAIR_ROUNDS:
        return _make_job_result(False, error=f"repair round limit ({MAX_REPAIR_ROUNDS}) exceeded", **kwargs)
    ctx.enqueue(kind, "reasoner", input_ref={"round": rounds + 1})
    return _make_job_result(True, requeued=True, **kwargs)


# ---------------------------------------------------------------------------
# Stage 1: Decompose
# ---------------------------------------------------------------------------

def handle_decompose(ctx: Any) -> Any:
    ctx.check()
    node, project = ctx.node, ctx.project
    _workspace_root(ctx)
    brief = node.get("spec_text") or project.get("brief") or ""
    target_stack = _target_stack(project, node, ctx.store)
    limits = _size_limits(ctx)
    # X9: max_components_per_level (default 7), NOT the D2 candidate count.
    # D2 candidate count is used by handle_select_map, passed separately.
    payload = {
        "brief": brief,
        "target_stack": target_stack,
        "max_components_per_level": limits["max_components_per_level"],
        "max_depth": limits["max_depth"],
        "size_limits": limits,
    }
    try:
        result = _call_structured(ctx, DECOMPOSE, payload, DECOMPOSE_SCHEMA, "decompose")
    except RuntimeError as e:
        return _make_job_result(False, error=str(e))
    applications = [a for a in (result.get("applications") or []) if isinstance(a, dict) and a.get("name")]
    components = list(result.get("components") or [])
    if not components and not applications:
        return _make_job_result(False, error="decompose returned neither components nor applications")
    if len(applications) == 1:
        # A single application: the root spec is also the application spec, so
        # its components stay children of the root and its language (if the model
        # chose one) becomes the project language.
        only = applications[0]
        components = list(only.get("components") or components)
        declared = str(only.get("language") or "").strip().lower()
        if declared and language_registry.is_registered(declared):
            _persist_language(project, node, ctx.store, declared)
    cm = {"components": components, "shared_entities": result["shared_entities"], "external_inputs": result["external_inputs"], "external_outputs": result["external_outputs"]}
    if applications:
        cm["applications"] = [
            {k: v for k, v in app.items() if k in {"name", "objective", "language", "platform"}}
            for app in applications
        ]
    ctx.store.update_node_contract(node["id"], cm)
    # Preserve the component map separately: the interfaces stage later replaces
    # the root contract with the interface contract.
    settings = dict(project.get("settings") or {})
    settings["component_map"] = cm
    ctx.store.update_project(project["id"], settings=settings)
    created_apps: list[dict[str, Any]] = []
    if len(applications) > 1:
        # Several applications (for example a server daemon and a phone UI):
        # each becomes an application spec in the tree with its own language,
        # platform and workspace, and owns its components.
        for app in applications:
            name = str(app["name"])
            language_id = str(app.get("language") or "").strip().lower()
            app_settings = selection.application_settings(
                language_id, platform=str(app.get("platform") or "any"), package_name=name
            )
            app_id = ctx.store.create_node(
                project["id"], name, "application",
                parent_id=node["id"],
                objective=str(app.get("objective") or ""),
                settings=app_settings,
            )
            app_map = {
                "components": list(app.get("components") or []),
                "shared_entities": cm["shared_entities"],
                "external_inputs": cm["external_inputs"],
                "external_outputs": cm["external_outputs"],
            }
            ctx.store.update_node_contract(app_id, app_map)
            _app_created, app_unresolved = ensure_component_children(
                ctx.store, project["id"], app_id, app_map
            )
            if app_unresolved:
                ctx.event(
                    "spec.decompose_unresolved",
                    f"Could not resolve dependencies for {name}: {', '.join(app_unresolved)}",
                    level="warning",
                    data={"application": name, "components": app_unresolved},
                )
            created_apps.append({"id": app_id, "name": name, "language": app_settings["language"]})
        ctx.event(
            "spec.decompose_applications",
            f"Project split into {len(created_apps)} applications",
            level="info",
            data={"applications": created_apps},
        )
    else:
        # Create a child node for each component so the spec tree is recursable (stage 11).
        _created, unresolved = ensure_component_children(ctx.store, project["id"], node["id"], cm)
        if unresolved:
            ctx.event("spec.decompose_unresolved", f"Could not resolve dependencies for: {', '.join(unresolved)}",
                      level="warning", data={"components": unresolved})
    ctx.artifact("report", json.dumps(cm, indent=2), f"component_map_{node['name']}.json")
    ctx.event("spec.decompose_done", f"Generated component map with {len(cm['components'])} components", level="info", data={"component_count": len(cm["components"]), "application_count": len(created_apps)})
    return _make_job_result(True, component_map=cm, applications=created_apps, prompt_id=get_prompt(DECOMPOSE).id)


# ---------------------------------------------------------------------------
# Stage 2: Select Map
# ---------------------------------------------------------------------------

def handle_select_map(ctx: Any) -> Any:
    ctx.check()
    node, project = ctx.node, ctx.project
    cm = node.get("contract") or {}
    candidates = cm.get("candidates", [])
    if not candidates or len(candidates) < 2:
        return _make_job_result(True, skipped=True, reason="no_candidates")
    payload = {"brief": project.get("brief", ""), "candidates": candidates}
    try:
        result = _call_structured(ctx, SELECT_MAP, payload, SELECT_MAP_SCHEMA, "select_map")
    except RuntimeError as e:
        return _make_job_result(False, error=str(e))
    selected = result["merged_map"]
    ctx.store.update_node_contract(node["id"], selected)
    ctx.artifact("report", json.dumps(selected, indent=2), f"selected_map_{node['name']}.json")
    ctx.event("spec.select_map_done", "Selected/merged component map", level="info", data={"selected_index": result["selected_index"]})
    return _make_job_result(True, selected_map=selected, prompt_id=get_prompt(SELECT_MAP).id)


# ---------------------------------------------------------------------------
# Stage 4: Interfaces
# ---------------------------------------------------------------------------

def handle_interfaces(ctx: Any) -> Any:
    ctx.check()
    node, project = ctx.node, ctx.project
    ws_root = _workspace_root(ctx)
    guard = _guard_manifest(ctx, ws_root)
    if guard is not None:
        return guard
    cm = node.get("contract") or {}
    brief = project.get("brief", "")
    language_id = selection.language_id_for_node(project, node, ctx.store)
    payload = {
        "brief": brief,
        "component_map": cm,
        "language": language_id or "",
        "level": "application" if str(node.get("kind") or "") == "application" else "project",
    }
    try:
        result = _call_structured(ctx, INTERFACES, payload, INTERFACES_SCHEMA, "interfaces")
    except RuntimeError as e:
        return _make_job_result(False, error=str(e))
    contract = result["contract"]
    replaced_language = _normalise_contract_language(contract, project, node, ctx.store)
    if replaced_language:
        ctx.event(
            "spec.contract_language_normalized",
            f"Contract declared '{replaced_language}'; selected language '{contract['language']}' kept",
            level="warning",
            data={"declared": replaced_language, "selected": contract["language"]},
        )
    elif language_id is None and contract.get("language"):
        ctx.event(
            "spec.contract_language_chosen",
            f"The model chose '{contract['language']}' for {node.get('name')}",
            level="info",
            data={"language": contract["language"]},
        )
    ctx.store.update_node_contract(node["id"], contract)
    _write_contract(ws_root, node, contract)
    ctx.artifact("contract", json.dumps(contract, indent=2), f"interfaces_{node['name']}.json")
    ctx.event("spec.interfaces_done", f"Generated interface contract with {len(contract.get('components', []))} components", level="info", data={"component_count": len(contract.get("components", []))})
    return _make_job_result(True, contract=contract, prompt_id=get_prompt(INTERFACES).id)


# ---------------------------------------------------------------------------
# Stage 6: Check Interfaces
# ---------------------------------------------------------------------------

def handle_check_interfaces(ctx: Any) -> Any:
    ctx.check()
    node = ctx.node
    contract = node.get("contract")
    if not contract:
        return _make_job_result(False, error="No contract found for node")
    code_findings = check_interfaces(contract)
    platform_findings = [f for f in code_findings if f.code.startswith("SPEC3_PLATFORM")]
    if platform_findings:
        # Platform placement is a contract fact, not a scenario gap: the model
        # cannot repair it by filling a gap, so fail deterministically instead
        # of looping through repair rounds.
        details = "; ".join(f.message for f in platform_findings)
        ctx.event(
            "spec.platform_violation",
            f"Platform isolation violated: {details}",
            level="error",
            data={"findings": [str(f) for f in platform_findings]},
        )
        return _make_job_result(
            False,
            error=f"platform isolation violated: {details}",
            findings=[str(f) for f in platform_findings],
        )
    code_findings = [f for f in code_findings if not f.code.startswith("SPEC3_PLATFORM")]
    if code_findings:
        gaps = []
        for f in code_findings:
            match = re.search(r"Scenario (\w+) step (\d+)", f.message)
            gaps.append({
                "scenario_id": match.group(1) if match else "",
                "step_index": int(match.group(2)) if match else 0,
                "issue": f.code.replace("SPEC3_", "").lower(),
                "missing_element": f.message.split("'")[1] if "'" in f.message else f.message,
                "suggested_fix": f"Fix {f.code}: {f.message}",
                "severity": f.severity,
            })
        if gaps:
            payload = {"contract": contract, "gaps": gaps}
            try:
                result = _call_structured(ctx, CHECK_INTERFACES, payload, CHECK_INTERFACES_SCHEMA, "check_interfaces")
                if not result.get("all_verified"):
                    ctx.event("spec.check_interfaces_gaps", f"Found {len(gaps)} gaps in contract", level="warning", data={"gaps": gaps})
                    return _requeue(ctx, "check_interfaces", _round(ctx), gaps=gaps, prompt_id=get_prompt(CHECK_INTERFACES).id)
            except RuntimeError as e:
                return _make_job_result(False, error=str(e))
    ctx.event("spec.check_interfaces_passed", "All interface checks passed", level="info")
    return _make_job_result(True, all_verified=True, prompt_id=get_prompt(CHECK_INTERFACES).id)

# ---------------------------------------------------------------------------
# Stage 8: Component Spec
# ---------------------------------------------------------------------------

def handle_component_spec(ctx: Any) -> Any:
    ctx.check()
    node, project = ctx.node, ctx.project
    ws_root = _workspace_root(ctx)
    guard = _guard_manifest(ctx, ws_root)
    if guard is not None:
        return guard
    is_application = str(node.get("kind") or "") == "application"
    parent_contract = node.get("contract") if is_application else _get_parent_contract(ctx, node)
    if not parent_contract:
        return _make_job_result(False, error="Parent contract not found")
    settings = dict(project.get("settings") or {})
    component_map = dict(settings.get("component_map") or {})
    component_info = next((c for c in parent_contract.get("components", []) if c["name"] == node["name"]), None)
    if component_info is None:
        component_info = next((c for c in component_map.get("components", []) if c["name"] == node["name"]), None)
    if component_info is None and is_application:
        # An application spec describes the data flowing between its components;
        # it does not need an entry in a parent component map.
        component_info = {"name": node["name"], "provides": [], "consumes": []}
    if not component_info:
        return _make_job_result(False, error=f"Component {node['name']} not found in parent contract")
    shared_entities = []
    for entity in (parent_contract.get("entities", []) or component_map.get("shared_entities", [])):
        used = any(entity["name"].lower() in p.get("signature", "").lower() for p in component_info.get("provides", []))
        used = used or (node["name"] in component_info.get("consumes", []))
        if used:
            shared_entities.append(entity)
    payload = {
        "component_name": node["name"],
        "objective": node.get("objective", ""),
        "shared_entities": shared_entities,
        "provides": component_info.get("provides", []),
        "consumes": component_info.get("consumes", []),
        "dependencies": node.get("depends_on", []),
        "target_stack": _target_stack(project, node, ctx.store),
        "platform": component_info.get("platform", "any"),
        # Application specs are purely functional: data that moves between
        # applications/components, never language-level interfaces.
        "level": "application" if is_application else "component",
        "components": [c.get("name") for c in parent_contract.get("components", []) if isinstance(c, dict)],
    }
    try:
        result = _call_structured(ctx, COMPONENT_SPEC, payload, COMPONENT_SPEC_SCHEMA, "component_spec")
    except RuntimeError as e:
        return _make_job_result(False, error=str(e))
    spec_markdown = result["spec_markdown"]
    _write_spec_file(ws_root, node, spec_markdown)
    # Persist to the store so lint/planning and downstream traceability can read it.
    ctx.store.update_node_spec(node["id"], spec_markdown)
    requirements = [{"id": r["id"], "text": r["text"], "testable": r.get("testable", True)} for r in result["requirements"]]
    ctx.store.replace_requirements(node["id"], requirements)
    ctx.artifact("spec", spec_markdown, f"SPEC-{node['name']}.md")
    if node.get("status") == "draft":
        ctx.store.transition_node_status(node["id"], "awaiting_approval", note="component spec ready for review")
    ctx.event("spec.component_spec_done", f"Generated spec for {node['name']} with {len(requirements)} requirements", level="info", data={"requirement_count": len(requirements)})
    return _make_job_result(True, spec=spec_markdown, requirements=requirements, prompt_id=get_prompt(COMPONENT_SPEC).id)


# ---------------------------------------------------------------------------
# Stage 9: Lint
# ---------------------------------------------------------------------------

def handle_lint(ctx: Any) -> Any:
    ctx.check()
    node = ctx.node
    ws_root = _workspace_root(ctx)
    spec_text = _read_spec_file(ws_root, node)
    if not spec_text:
        return _make_job_result(False, error="No spec file found")
    parent_contract = _get_parent_contract(ctx, node)
    findings = lint_spec(spec_text, parent_contract, f"SPEC-{node['name']}.md")
    if findings:
        error_count = sum(1 for f in findings if f.severity == "error")
        ctx.event("spec.lint_failed", f"Lint found {error_count} errors, {len(findings) - error_count} warnings", level="warning" if error_count else "info", data={"findings": [str(f) for f in findings]})
        return _requeue(ctx, "lint", _round(ctx), findings=[str(f) for f in findings])
    ctx.event("spec.lint_passed", "Spec lint passed", level="info")
    return _make_job_result(True, findings=[])


# ---------------------------------------------------------------------------
# Stage 10: Reconcile
# ---------------------------------------------------------------------------

def handle_reconcile(ctx: Any) -> Any:
    ctx.check()
    node, _project = ctx.node, ctx.project
    siblings = _get_siblings(ctx, node)
    if len(siblings) <= 1:
        return _make_job_result(True, skipped=True, reason="no_siblings")
    sibling_specs = []
    for sib in siblings:
        if sib["id"] == node["id"]:
            continue
        spec_text = ctx.store.get_node(sib["id"]).get("spec_text", "")
        if spec_text:
            sibling_specs.append({"name": sib["name"], "spec": spec_text})
    if not sibling_specs:
        return _make_job_result(True, skipped=True, reason="no_sibling_specs")
    parent_contract = _get_parent_contract(ctx, node)
    payload = {"current_component": node["name"], "sibling_specs": sibling_specs, "parent_contract": parent_contract}
    try:
        result = _call_structured(ctx, RECONCILE, payload, RECONCILE_SCHEMA, "reconcile")
    except RuntimeError as e:
        return _make_job_result(False, error=str(e))
    findings = result.get("findings", [])
    error_findings = [f for f in findings if f.get("severity") == "error"]
    if error_findings:
        ctx.event("spec.reconcile_errors", f"Reconcile found {len(error_findings)} errors", level="error", data={"findings": findings})
        return _requeue(ctx, "reconcile", _round(ctx), findings=findings)
    ctx.event("spec.reconcile_passed", "Sibling reconciliation passed", level="info", data={"findings": findings})
    return _make_job_result(True, findings=findings, prompt_id=get_prompt(RECONCILE).id)


# ---------------------------------------------------------------------------
# Stage -1: Info Gathering (structured project intake)
# ---------------------------------------------------------------------------

def handle_intake(ctx: Any) -> Any:
    """Act as a product manager: ask focused questions, then hand off to design."""
    ctx.check()
    project = ctx.project
    settings = dict(project.get("settings") or {})
    intake = dict(settings.get("intake") or {})
    forced = bool((ctx.job.get("input_ref") or {}).get("force_refine"))
    payload = {
        "force_design": forced,
        "brief": project.get("brief", ""),
        "intake": intake,
        "answers": intake.get("answers") or {},
        "previous_questions": settings.get("intake_questions") or [],
        "readiness_summary": settings.get("intake_readiness_summary") or "",
    }
    try:
        result = _call_structured(ctx, INTAKE, payload, INTAKE_SCHEMA, "intake")
    except RuntimeError as exc:
        # The model could not analyse the answers. Put the questions back so the
        # owner can correct or retry them; their saved answers stay pre-filled.
        settings["intake_waiting"] = bool(settings.get("intake_questions"))
        ctx.store.update_project(project["id"], settings=settings)
        ctx.event(
            "spec.intake_failed",
            f"Info gathering failed: {exc}",
            level="error",
            data={"questions": settings.get("intake_questions") or []},
        )
        return _make_job_result(False, error=str(exc))

    questions = result.get("questions") or []
    ready = bool(result.get("ready_for_design")) or forced
    if forced:
        questions = []
    if not ready and not questions:
        # Avoid a tight planner loop if a model returns neither readiness nor a
        # follow-up question.
        questions = [{
            "id": "Q1",
            "question": "What else should we know before design begins?",
            "why": "More detail is required to design the solution",
        }]
    settings["intake_questions"] = questions
    settings["intake_readiness_summary"] = result.get("readiness_summary", "")
    settings["intake_refined_brief"] = result.get("refined_brief", "")
    settings["intake_guardrails"] = result.get("guardrails") or {}
    settings["intake_waiting"] = not ready and bool(questions)

    if ready:
        settings["intake_complete"] = True
        settings["clarified"] = True
        refined = str(result.get("refined_brief") or "").strip()
        if refined:
            roots = ctx.store.list_nodes(project["id"], parent_id=None) or []
            if roots:
                ctx.store.update_node_spec(roots[0]["id"], refined)
        ctx.event("spec.intake_ready", "Info gathering complete; design can begin",
                  level="info", data={"summary": settings["intake_readiness_summary"]})
    else:
        ctx.event("spec.intake_questions", f"Info gathering needs {len(questions)} answer(s)",
                  level="info", data={"questions": questions})

    ctx.store.update_project(project["id"], settings=settings)
    return _make_job_result(True, ready_for_design=ready, questions=questions,
                            prompt_id=get_prompt(INTAKE).id)


# ---------------------------------------------------------------------------
# Stage 0: Clarify
# ---------------------------------------------------------------------------

def handle_clarify(ctx: Any) -> Any:
    ctx.check()
    project = ctx.project
    brief = project.get("brief", "")
    target_stack = _target_stack(project)
    payload = {"brief": brief, "target_stack": target_stack}
    try:
        result = _call_structured(ctx, CLARIFY, payload, CLARIFY_SCHEMA, "clarify")
    except RuntimeError as e:
        return _make_job_result(False, error=str(e))
    questions = result.get("questions", [])
    detected = language_support.unsupported_languages_in(_language_context(project))
    if detected:
        # Never substitute: surface the request as an explicit owner question and
        # keep the project's language untouched until the owner answers.
        supported = ", ".join(language_support.supported_languages())
        others = [q for q in questions if q.get("category") != "language"][:4]
        merged = [{
            "question": (
                f"The brief asks for {', '.join(detected)}, which N-AI does not support yet. "
                f"Which supported language should this project use? ({supported})"
            ),
            "default_answer": language_support.supported_languages()[0],
            "category": "language",
        }] + others
        questions = [{**q, "id": f"Q{index}"} for index, q in enumerate(merged, 1)]
        ctx.event(
            "spec.unsupported_language",
            f"Brief requests unsupported language(s): {', '.join(detected)}",
            level="warning",
            data={"requested": detected, "supported": language_support.supported_languages()},
        )
    # Persist assumptions so the planner does not re-queue clarify forever.
    settings = dict(project.get("settings") or {})
    settings["clarified"] = True
    settings["clarify_questions"] = questions
    settings["assumptions"] = [q.get("default_answer") for q in questions if q.get("default_answer")]
    if detected:
        settings["language_request"] = detected
    ctx.store.update_project(project["id"], settings=settings)
    ctx.event("spec.clarify_done", f"Generated {len(questions)} clarification questions", level="info", data={"questions": questions})
    return _make_job_result(True, questions=questions, prompt_id=get_prompt(CLARIFY).id)