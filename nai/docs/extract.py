"""Interface extractors: regenerate the content of ``nai-interface`` blocks (design section 3.4).

Two trust classes:

* ``python-api`` and ``json-schema`` only *read* files under the project root (ast / bytes), so they
  are safe for any repo.
* ``cli``, ``http-routes``, ``job-kinds`` and ``sql-schema`` must import (and call) code. They are
  allowed **only for modules of N-AI's own installed package** (``nai.*``), never for a target a repo
  names, so a repo's docs cannot make N-AI execute that repo's code (docs/design/unit-docs.md, section 9).

``contract`` blocks are authored (generated projects) and validated, not regenerated.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import importlib.util
import json
import sqlite3
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import pointers
from .markdown import MachineBlock
from .model import DocsError, Unit

ExtractFn = Callable[[MachineBlock, Unit, Path], str]


# ----------------------------------------------------------------------------- trust
def _nai_package_dir() -> Path:
    import nai

    if not nai.__file__:
        raise DocsError("cannot locate the nai package")
    return Path(nai.__file__).resolve().parent


def _trusted_callable(target: str) -> Callable[..., Any]:
    """Resolve ``module:attr`` only if the module is part of the installed nai package."""
    module_name, sep, attr = target.partition(":")
    if not sep or not module_name or not attr:
        raise DocsError(f"target must be 'module:callable', got {target!r}")
    if module_name != "nai" and not module_name.startswith("nai."):
        raise DocsError(f"target {target!r}: only N-AI's own modules (nai.*) may be imported for extraction")
    spec = importlib.util.find_spec(module_name)
    origin = Path(spec.origin).resolve() if spec and spec.origin else None
    pkg = _nai_package_dir()
    if origin is None or (origin != pkg and pkg not in origin.parents):
        raise DocsError(f"target {target!r} does not resolve inside the installed nai package")
    module = importlib.import_module(module_name)
    obj: Any = module
    for part in attr.split("."):
        obj = getattr(obj, part, None)
        if obj is None:
            raise DocsError(f"target {target!r}: {part!r} not found")
    if not callable(obj):
        raise DocsError(f"target {target!r} is not callable")
    return obj


# ----------------------------------------------------------------------------- python-api
def python_api(block: MachineBlock, unit: Unit, root: Path) -> str:
    """Public signatures of the unit's code_paths (or of the paths in ``target``, comma-separated)."""
    raw = [t.strip() for t in block.target.split(",") if t.strip()] if block.target else unit.code_paths
    if not raw:
        raise DocsError("python-api block: the unit has no code_paths and the block names no target")
    sections: list[str] = []
    for item in raw:
        ptr = pointers.parse(item)
        for path in pointers.resolve(root, ptr):
            adapter = pointers.adapter_for(path)
            if adapter is None or getattr(adapter, "id", "") != "python":
                continue
            source = pointers.read_text(path)
            hook = getattr(adapter, "public_interface", None)
            text = hook(source, ptr.symbol) if hook else adapter.extract_signatures(source)
            if ptr.symbol and not text:
                raise DocsError(f"python-api block: {item} is not defined")
            if text:
                label = path.relative_to(root.resolve()).as_posix() + (f"::{ptr.symbol}" if ptr.symbol else "")
                sections.append(f"# {label}\n{text}")
    if not sections:
        raise DocsError("python-api block: no Python code under the unit's code_paths")
    return "\n\n".join(sections)


# ----------------------------------------------------------------------------- json-schema
def json_schema(block: MachineBlock, unit: Unit, root: Path) -> str:
    if not block.target:
        raise DocsError("json-schema block needs target=\"<relative glob>\"")
    lines: list[str] = []
    for path in pointers.resolve(root, pointers.parse(block.target)):
        data = path.read_bytes()
        rel = path.relative_to(root.resolve()).as_posix()
        try:
            schema = json.loads(data)
        except ValueError:
            raise DocsError(f"json-schema block: {rel} is not JSON") from None
        props = sorted((schema.get("properties") or {}).keys()) if isinstance(schema, dict) else []
        required = sorted(schema.get("required") or []) if isinstance(schema, dict) else []
        lines.append(f"{rel}  sha256:{hashlib.sha256(data).hexdigest()[:16]}")
        if props:
            lines.append(f"  properties: {', '.join(props)}")
        if required:
            lines.append(f"  required: {', '.join(required)}")
    if not lines:
        raise DocsError(f"json-schema block: {block.target} matches no files")
    return "\n".join(lines)


# ----------------------------------------------------------------------------- cli
class _Captured(Exception):
    def __init__(self, parser: argparse.ArgumentParser):
        super().__init__("captured")
        self.parser = parser


def _capture_parser(fn: Callable[..., Any]) -> argparse.ArgumentParser:
    """Call a ``build_parser()`` or an ``fn(argv)`` entry point, stopping at its first parse_args."""
    def stop(self: argparse.ArgumentParser, *a: Any, **kw: Any) -> Any:
        raise _Captured(self)

    original = (argparse.ArgumentParser.parse_args, argparse.ArgumentParser.parse_known_args)
    argparse.ArgumentParser.parse_args = stop  # type: ignore[method-assign]
    argparse.ArgumentParser.parse_known_args = stop  # type: ignore[method-assign]
    import inspect

    try:
        params = [p for p in inspect.signature(fn).parameters.values()
                  if p.default is inspect.Parameter.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    except (TypeError, ValueError):
        params = []
    try:
        result = fn([]) if params or _takes_argv(fn) else fn()
    except _Captured as captured:
        return captured.parser
    finally:
        argparse.ArgumentParser.parse_args, argparse.ArgumentParser.parse_known_args = original  # type: ignore[method-assign]
    if isinstance(result, argparse.ArgumentParser):
        return result
    raise DocsError("cli block: the target neither returned a parser nor parsed arguments")


def _takes_argv(fn: Callable[..., Any]) -> bool:
    """``main(argv=None)`` style entry points: pass ``[]`` so they never read the real ``sys.argv``."""
    import inspect

    try:
        first = next(iter(inspect.signature(fn).parameters.values()), None)
    except (TypeError, ValueError):
        return False
    return first is not None and first.name in ("argv", "args") and first.kind != first.KEYWORD_ONLY


def _render_parser(parser: argparse.ArgumentParser, prog: str, out: list[str], depth: int = 0) -> None:
    indent = "  " * depth
    out.append(f"{indent}{prog}")
    subparsers: list[argparse._SubParsersAction] = []
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if isinstance(action, argparse._SubParsersAction):
            subparsers.append(action)
            continue
        if action.option_strings:
            name = "/".join(sorted(action.option_strings, key=lambda o: (not o.startswith("--"), o)))
            takes_value = action.nargs != 0
            meta = f" {action.metavar or action.dest.upper()}" if takes_value else ""
        else:
            name, meta = str(action.metavar or action.dest), ""
        extras = []
        if action.required and action.option_strings:
            extras.append("required")
        if action.nargs not in (None, 0):
            extras.append(f"nargs={action.nargs}")
        if action.choices is not None and not isinstance(action, argparse._SubParsersAction):
            extras.append("choices=" + "|".join(str(c) for c in action.choices))
        out.append(f"{indent}  {name}{meta}" + (f"  [{', '.join(extras)}]" if extras else ""))
    for sub in subparsers:
        for name in sorted(sub.choices):
            _render_parser(sub.choices[name], f"{prog} {name}", out, depth + 1)


def cli(block: MachineBlock, unit: Unit, root: Path) -> str:
    if not block.target:
        raise DocsError("cli block needs target=\"nai.module:build_parser_or_main\"")
    parser = _capture_parser(_trusted_callable(block.target))
    label = block.target.split(":", 1)[0]
    out: list[str] = []
    _render_parser(parser, parser.prog if parser.prog not in ("", "-c", "pytest") else label, out)
    return "\n".join(out)


# ----------------------------------------------------------------------------- http-routes
def http_routes(block: MachineBlock, unit: Unit, root: Path) -> str:
    if not block.target:
        raise DocsError("http-routes block needs target=\"nai.module:create_app\"")
    factory = _trusted_callable(block.target)
    with tempfile.TemporaryDirectory(prefix="nai-docs-") as tmp:
        from ..store import Store

        db = Path(tmp) / "nai.sqlite3"
        Store(db).close()
        app = factory(db)
        rows: list[str] = []
        for route in getattr(app, "routes", []):
            path = getattr(route, "path", "")
            methods = sorted(getattr(route, "methods", None) or [])
            endpoint = getattr(getattr(route, "endpoint", None), "__name__", "")
            if methods:
                rows.extend(f"{m:6} {path}  -> {endpoint}" for m in methods if m != "HEAD")
            else:
                rows.append(f"MOUNT  {path}")
    return "\n".join(sorted(rows, key=lambda r: (r.split()[1] if len(r.split()) > 1 else r, r)))


# ----------------------------------------------------------------------------- job-kinds
class _FakeRegistry:
    def __init__(self) -> None:
        self.kinds: list[tuple[str, bool, str]] = []

    def register(self, kind: str, handler: Callable[..., Any], uses_model: bool = True, **_kw: Any) -> None:
        self.kinds.append((kind, bool(uses_model), f"{handler.__module__}.{handler.__qualname__}"))


class _FakeRunner:
    def __init__(self) -> None:
        self.registry = _FakeRegistry()
        self.planners: list[str] = []

    def register_planner(self, fn: Callable[..., Any]) -> None:
        self.planners.append(f"{fn.__module__}.{fn.__qualname__}")


def job_kinds(block: MachineBlock, unit: Unit, root: Path) -> str:
    if not block.target:
        raise DocsError("job-kinds block needs target=\"nai.module:register\"")
    runner = _FakeRunner()
    _trusted_callable(block.target)(runner)
    lines = [f"{kind:18} uses_model={'yes' if model else 'no ':3}  {handler}"
             for kind, model, handler in sorted(runner.registry.kinds)]
    lines += [f"planner {name}" for name in sorted(runner.planners)]
    return "\n".join(lines)


# ----------------------------------------------------------------------------- sql-schema
def sql_schema(block: MachineBlock, unit: Unit, root: Path) -> str:
    """Schema of a database created by a trusted factory (e.g. ``nai.store:Store``) in a temp dir.

    ``target="nai.store:Store#projects,nodes"`` restricts the block to those tables (and their indexes and
    triggers), so each unit can carry the schema of the tables it owns."""
    if not block.target:
        raise DocsError("sql-schema block needs target=\"nai.module:Factory[#table,table]\"")
    target, _, table_list = block.target.partition("#")
    tables = [t.strip() for t in table_list.split(",") if t.strip()] if table_list else []
    bad = [t for t in tables if not t.replace("_", "").isalnum()]
    if bad:
        raise DocsError(f"sql-schema block: invalid table names {', '.join(bad)}")
    factory = _trusted_callable(target)
    with tempfile.TemporaryDirectory(prefix="nai-docs-") as tmp:
        db = Path(tmp) / "schema.sqlite3"
        obj = factory(db)
        with contextlib.suppress(Exception):
            obj.close()
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            rows = conn.execute(
                "SELECT type, name, sql, tbl_name FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
                "ORDER BY CASE type WHEN 'table' THEN 0 WHEN 'view' THEN 1 WHEN 'index' THEN 2 ELSE 3 END, name"
            ).fetchall()
        finally:
            conn.close()
    if tables:
        known = {r[3] for r in rows}
        missing = sorted(set(tables) - known)
        if missing:
            raise DocsError(f"sql-schema block: no such tables: {', '.join(missing)}")
        rows = [r for r in rows if r[3] in tables]
    return "\n".join(" ".join(str(sql).split()) + ";" for _type, _name, sql, _tbl in rows)


# ----------------------------------------------------------------------------- contract
def contract(block: MachineBlock, unit: Unit, root: Path) -> str:
    """Authored, not generated: validate it is a JSON object and return it unchanged."""
    try:
        data = json.loads(block.body or "null")
    except ValueError as exc:
        raise DocsError(f"contract block is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise DocsError("contract block must be a JSON object")
    return block.body.rstrip("\n")


EXTRACTORS: dict[str, ExtractFn] = {
    "python-api": python_api,
    "json-schema": json_schema,
    "cli": cli,
    "http-routes": http_routes,
    "job-kinds": job_kinds,
    "sql-schema": sql_schema,
    "contract": contract,
}
GENERATED_KINDS = tuple(k for k in EXTRACTORS if k != "contract")


def generate(block: MachineBlock, unit: Unit, root: Path) -> str:
    """The content a block should have now (raises DocsError with a reason when it cannot be produced)."""
    fn = EXTRACTORS.get(block.kind)
    if fn is None:
        raise DocsError(f"no extractor for kind {block.kind!r}")
    return fn(block, unit, root).rstrip("\n")
