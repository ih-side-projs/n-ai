"""Which language builds which node (per-application selection).

A project is a *project spec* (the root node).  It contains one or more
*application specs*: nodes of kind ``application`` that own a language, a
platform and a workspace.  Components live below an application.  A single
application project keeps its language on the project (the root is also the
application), so the older layout keeps working.

Resolution order for a node:

1. the node's own ``settings.language`` (an application node);
2. the nearest ``application`` ancestor's ``settings.language``;
3. the project's ``settings.language`` (single-application projects);
4. the ``language`` field of the nearest frozen contract (the model's choice at
   spec time), when it names a registered adapter.

``None`` means the owner has not decided yet; the build must not guess.
"""

from __future__ import annotations

from typing import Any

from . import registry

UNDECIDED = (
    "no programming language is set for this application; choose one in the "
    "dashboard (application page) or let the spec model pick one"
)


def _settings(obj: dict[str, Any] | None) -> dict[str, Any]:
    value = (obj or {}).get("settings")
    return value if isinstance(value, dict) else {}


def language_of(obj: dict[str, Any] | None) -> str:
    """The normalised ``settings.language`` of *obj* ("" when unset)."""
    return str(_settings(obj).get("language") or "").strip().lower()


def ancestor_chain(store: Any, node: dict[str, Any]) -> list[dict[str, Any]]:
    """*node* followed by its ancestors, nearest first (cycle-safe)."""
    chain = [node]
    seen = {node.get("id")}
    parent_id = node.get("parent_id")
    while parent_id and parent_id not in seen:
        parent = store.get_node(parent_id) if store is not None else None
        if parent is None:
            break
        chain.append(parent)
        seen.add(parent.get("id"))
        parent_id = parent.get("parent_id")
    return chain


def application_of(store: Any, node: dict[str, Any]) -> dict[str, Any] | None:
    """The nearest ``application`` node for *node* (itself included), if any."""
    for candidate in ancestor_chain(store, node):
        if str(candidate.get("kind") or "") == "application":
            return candidate
    return None


def language_id_for_node(
    project: dict[str, Any] | None,
    node: dict[str, Any] | None,
    store: Any | None = None,
) -> str | None:
    """Resolve the language id for *node*; ``None`` when nobody decided."""
    node = node or {}
    chain = ancestor_chain(store, node) if (store is not None and node.get("id")) else [node]
    for candidate in chain:
        declared = language_of(candidate)
        if declared:
            return declared
    project_language = registry.language_id_for(project)
    if project_language:
        return project_language
    for candidate in chain:
        contract = candidate.get("contract") or {}
        declared = str(contract.get("language") or "").strip().lower() if isinstance(contract, dict) else ""
        if declared and registry.is_registered(declared):
            return declared
    return None


def adapter_for_node(
    project: dict[str, Any] | None,
    node: dict[str, Any] | None,
    store: Any | None = None,
) -> Any:
    """The adapter that builds *node*, raising when the language is undecided."""
    language_id = language_id_for_node(project, node, store)
    if not language_id:
        raise registry.UnknownLanguageError(UNDECIDED)
    return registry.get(language_id)


def application_settings(language_id: str, *, platform: str = "any", package_name: str = "") -> dict[str, Any]:
    """Normalised settings payload for an application node."""
    settings: dict[str, Any] = {"language": str(language_id or "").strip().lower()}
    if platform and platform != "any":
        settings["platform"] = str(platform)
    if package_name:
        settings["package_name"] = str(package_name)
    return settings


__all__ = [
    "UNDECIDED",
    "adapter_for_node",
    "ancestor_chain",
    "application_of",
    "application_settings",
    "language_id_for_node",
    "language_of",
]
