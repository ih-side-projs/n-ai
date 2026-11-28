"""UI regressions: opaque modals, complete class coverage, readable Q&A tables."""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "nai" / "web"
CSS = (WEB / "static" / "app.css").read_text(encoding="utf-8")
TEMPLATES = {path.name: path.read_text(encoding="utf-8") for path in (WEB / "templates").glob("*.html")}


def _css_var_defined(name: str) -> bool:
    return re.search(rf"^\s*{re.escape(name)}\s*:", CSS, re.M) is not None


def test_modal_dialogs_have_an_opaque_background():
    rule = re.search(r"\.modal-dialog\s*\{([^}]*)\}", CSS)
    assert rule, "missing .modal-dialog rule"
    body = rule.group(1)
    background = re.search(r"background(?:-color)?:\s*([^;]+);", body)
    assert background, "the modal has no background at all"
    value = background.group(1).strip()
    assert value != "transparent"
    # A var() that is never defined computes to transparent, which is exactly the
    # bug this test guards against.
    for name in re.findall(r"var\((--[A-Za-z0-9_-]+)", value):
        assert _css_var_defined(name), f"{name} is used but never defined"


def test_every_dialog_in_the_templates_uses_the_modal_class():
    dialogs = [
        (name, match) for name, text in TEMPLATES.items()
        for match in re.findall(r"<dialog[^>]*>", text)
    ]
    assert dialogs, "expected at least one <dialog>"
    for name, tag in dialogs:
        assert "modal-dialog" in tag, f"{name}: {tag} is not styled as a modal"


def test_layout_and_form_classes_are_styled():
    """Guards the 'unstyled panel / transparent modal' class of bug.

    These classes carry layout or colour; an undefined one silently falls back to
    browser defaults (a full-width stack, a transparent dialog).
    """
    required = (
        "modal-dialog", "modal-form", "modal-heading", "form-actions",
        "breadcrumbs", "path-text", "summary-grid", "content-grid", "panel",
        "spec-textarea", "wide-textarea", "guardrail-details", "intake-form",
        "intake-history", "qa-list", "compact-dl", "table-wrap", "spec-tree",
        "count-pill", "status", "phase-badge", "metric-card", "button-group",
        "inline-form", "empty-state",
    )
    missing = [name for name in required if f".{name}" not in CSS]
    assert not missing, f"CSS is missing: {missing}"
    for text in TEMPLATES.values():
        for name in required:
            if f'class="{name}' in text or f" {name}" in text:
                break
    # Every required class is actually used somewhere, so the list cannot rot.
    used = " ".join(TEMPLATES.values())
    assert all(name in used for name in required), "a required class is unused"


def test_button_spellings_are_both_styled():
    for suffix in ("primary", "secondary", "danger", "success", "warning", "ghost", "small"):
        assert f".button-{suffix}" in CSS, suffix
        assert f".button.{suffix}" in CSS, suffix


def test_question_history_uses_the_two_column_list():
    project = TEMPLATES["project.html"]
    assert 'class="qa-list"' in project
    rule = re.search(r"\.qa-list\s*>\s*div\s*\{([^}]*)\}", CSS)
    assert rule, "missing .qa-list row rule"
    columns = re.search(r"grid-template-columns:\s*([^;]+);", rule.group(1))
    assert columns, "the Q&A rows need explicit columns"
    # Both columns must be allowed to shrink (minmax(0, ...)), or a long question
    # starves the answer column down to one character per line.
    assert columns.group(1).count("minmax(0") == 2, columns.group(1)
    assert "overflow-wrap: anywhere" in CSS


def test_intake_form_hides_itself_once_submitted():
    project = TEMPLATES["project.html"]
    assert "Questions and answers" in project
    # The form only renders while the owner is being waited on.
    assert "{% elif questions %}" in project
    assert "data-auto-refresh" in project
