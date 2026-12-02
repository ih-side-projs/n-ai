"""Python public-interface and symbol extraction (``ast`` only; nothing is imported or executed).

Backs the optional ``LanguageAdapter`` hooks ``public_interface`` and ``symbol_source`` used by
unit docs (docs/design/unit-docs.md, sections 3.3-3.4). Unlike ``extract_stub_signatures``
(which feeds contract stubs and keeps private helpers and full docstrings), this emits only the
public surface: public names, signature lines and the first docstring line.
"""
from __future__ import annotations

import ast

_DefNode = ast.FunctionDef | ast.AsyncFunctionDef


def _public(name: str) -> bool:
    return not name.startswith("_") or name == "__init__"


def _first_doc_line(node: ast.AST) -> str:
    doc = ast.get_docstring(node) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else None
    return doc.strip().splitlines()[0].strip() if doc and doc.strip() else ""


def _decorators(node: _DefNode | ast.ClassDef, indent: str) -> list[str]:
    return [f"{indent}@{ast.unparse(d)}" for d in node.decorator_list]


def _render_def(node: _DefNode, indent: str) -> list[str]:
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    lines = _decorators(node, indent) + [f"{indent}{prefix} {node.name}({ast.unparse(node.args)}){ret}: ..."]
    doc = _first_doc_line(node)
    if doc:
        lines.append(f"{indent}    # {doc}")
    return lines


def _render_class(node: ast.ClassDef, indent: str = "") -> list[str]:
    bases = [ast.unparse(b) for b in node.bases] + [ast.unparse(k) for k in node.keywords]
    lines = _decorators(node, indent) + [f"{indent}class {node.name}{'(' + ', '.join(bases) + ')' if bases else ''}:"]
    doc = _first_doc_line(node)
    if doc:
        lines.append(f"{indent}    # {doc}")
    members = 0
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and _public(item.name):
            lines += _render_def(item, indent + "    ")
            members += 1
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and _public(item.target.id):
            lines.append(f"{indent}    {ast.unparse(item.target)}: {ast.unparse(item.annotation)}")
            members += 1
        elif isinstance(item, ast.ClassDef) and _public(item.name):
            lines += _render_class(item, indent + "    ")
            members += 1
    if not members:
        lines.append(f"{indent}    ...")
    return lines


def _render(node: ast.AST) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return _render_def(node, "")
    if isinstance(node, ast.ClassDef):
        return _render_class(node)
    return []


def _find(tree: ast.Module, symbol: str) -> ast.AST | None:
    node: ast.AST = tree
    for part in symbol.split("."):
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            return None
        match = next((n for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                      and n.name == part), None)
        if match is None:
            return None
        node = match
    return node if node is not tree else None


def public_interface(source: str, symbol: str | None = None) -> str:
    """Public signatures of a module, or of one symbol (``Class`` or ``Class.method``)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return ""
    if symbol:
        node = _find(tree, symbol)
        return "\n".join(_render(node)) if node is not None else ""
    out: list[list[str]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and _public(node.name):
            out.append(_render(node))
    exports = _reexports(tree, {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                                                                             ast.ClassDef))})
    if exports:
        out.append([f"# re-exports: {', '.join(exports)}"])
    return "\n\n".join("\n".join(lines) for lines in out)


def _reexports(tree: ast.Module, defined: set[str]) -> list[str]:
    """Public names a module re-exports: its literal ``__all__`` (minus local defs), else its module-level
    ``from x import name`` bindings. Facade modules (package ``__init__``) are interfaces too."""
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            try:
                declared = ast.literal_eval(node.value)
            except ValueError:
                break
            if isinstance(declared, (list, tuple)):
                return sorted(str(n) for n in declared if str(n) not in defined and _public(str(n)))
    bound_names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module != "__future__":
            for alias in node.names:
                bound = alias.asname or alias.name
                if alias.name != "*" and _public(bound) and not bound.startswith("_"):
                    bound_names.add(bound)
    return sorted(bound_names - defined)


def symbol_source(source: str, symbol: str) -> str | None:
    """Exact source of ``symbol`` (decorators included), or None if it is not defined."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    node = _find(tree, symbol)
    if node is None or not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return None
    start = min([node.lineno] + [d.lineno for d in node.decorator_list])
    end = node.end_lineno or node.lineno
    lines = source.splitlines()
    return "\n".join(lines[start - 1:end])


def defined_symbols(source: str) -> list[str]:
    """Dotted names of every def/class (nested classes and methods included), in source order."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    names: list[str] = []

    def walk(body: list[ast.stmt], prefix: str) -> None:
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.append(prefix + n.name)
                if isinstance(n, ast.ClassDef):
                    walk(n.body, prefix + n.name + ".")

    walk(tree.body, "")
    return names
