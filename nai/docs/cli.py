"""``nai docs``: scaffold, check, index, pack, show, stale, ack and sync for unit docs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .. import paths
from . import check as checks
from . import index, ops, pack, pointers, tree
from .model import INDEX_FILE, LEVELS, DocsError


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="nai docs", description="Hierarchical unit docs: check, index, packs.")
    ap.add_argument("--repo", default=None, help="Repository root (default: the git top-level of the current dir)")
    ap.add_argument("--root", default=None, help="Docs root, relative to the repo (default: docs/units, then specs)")
    sub = ap.add_subparsers(dest="action", required=True)

    sc = sub.add_parser("scaffold", help="Create a unit with unreviewed skeleton docs")
    sc.add_argument("id")
    sc.add_argument("--level", required=True, choices=LEVELS)
    sc.add_argument("--parent", default="", help="Parent unit id (omit for the project)")
    sc.add_argument("--title", required=True)
    sc.add_argument("--code", action="append", default=[], metavar="POINTER", help="code_paths entry; repeatable")
    sc.add_argument("--test", action="append", default=[], metavar="POINTER", help="test_paths entry; repeatable")
    sc.add_argument("--language", default=None, help="overrides.language (e.g. python)")

    ck = sub.add_parser("check", help="Validate docs; exit 1 on errors")
    ck.add_argument("--json", action="store_true")
    ck.add_argument("--strict", action="store_true", help="Warnings fail too")
    ck.add_argument("--fast", action="store_true", help="Skip regenerating interface blocks")
    ck.add_argument("-v", "--verbose", action="store_true", help="Also print info findings")

    ix = sub.add_parser("index", help=f"Generate {INDEX_FILE}")
    ix.add_argument("--check", action="store_true", help="Only report whether it is up to date")

    pk = sub.add_parser("pack", help="Assemble a unit's context pack (loading rule) and print its token count")
    pk.add_argument("unit")
    pk.add_argument("--changing-interface", action="store_true", help="Also load callers' interfaces")
    pk.add_argument("--with-code", action="store_true", help="Include the unit's code_paths source")
    pk.add_argument("--job-kind", default="implement", help="Knowledge-pack sections for this job kind")
    pk.add_argument("--full-neighbours", action="store_true",
                    help="Include used units' whole interfaces, not only the symbols this unit imports")
    pk.add_argument("--json", action="store_true", help="Print the section/token breakdown as JSON only")
    pk.add_argument("--table", action="store_true", help="Print only the token table")

    sh = sub.add_parser("show", help="Print the source a code pointer names, or a unit's pointers")
    sh.add_argument("target", help="A pointer (path or path::Symbol) or a unit id")

    st = sub.add_parser("stale", help="List docs whose code or text changed since the last ack")
    st.add_argument("--json", action="store_true")

    ak = sub.add_parser("ack", help="Record doc and code hashes after confirming the docs are accurate")
    ak.add_argument("units", nargs="*")
    ak.add_argument("--all", action="store_true")

    sy = sub.add_parser("sync", help="Regenerate interface blocks from code")
    sy.add_argument("units", nargs="*")
    return ap


def _repo(args: argparse.Namespace) -> Path:
    return Path(args.repo).resolve() if args.repo else tree.repo_root_for(Path.cwd())


def _load(args: argparse.Namespace) -> tree.DocTree | None:
    repo = _repo(args)
    root = tree.find_docs_root(repo, args.root)
    if root is None or not root.is_dir():
        where = args.root or "docs/units or specs"
        print(f"no unit docs found under {repo} ({where})", file=sys.stderr)
        return None
    return tree.load(repo, root)


def _select(t: tree.DocTree, ids: list[str], all_units: bool) -> list:
    if all_units or not ids:
        return t.walk()
    missing = [i for i in ids if i not in t.units]
    if missing:
        raise DocsError(f"unknown units: {', '.join(missing)}")
    return [t.units[i] for i in ids]


def docs_main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _dispatch(args)
    except (DocsError, paths.LayoutError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def _dispatch(args: argparse.Namespace) -> int:
    if args.action == "scaffold":
        repo = _repo(args)
        root = tree.find_docs_root(repo, args.root) or (repo / "docs" / "units")
        parent_dir = None
        if args.parent:
            if not root.is_dir():
                raise DocsError(f"docs root {root} does not exist; scaffold the project first")
            existing = tree.load(repo, root)
            if args.parent not in existing.units:
                raise DocsError(f"parent {args.parent!r} not found")
            parent_dir = existing.units[args.parent].dir
        target = ops.scaffold(repo, root, args.id, level=args.level, title=args.title, parent=args.parent,
                              parent_dir=parent_dir, code_paths=args.code, test_paths=args.test,
                              language=args.language)
        created = tree.load(repo, root)
        if args.id in created.units:
            ops.sync_unit(created, created.units[args.id])
        print(f"created {target.relative_to(repo) if target.is_relative_to(repo) else target}; "
              "fill in the nai:todo placeholders, then run `nai docs index`")
        return 0

    t = _load(args)
    if t is None:
        return 0 if args.action in ("check", "stale", "index") else 1

    if args.action == "check":
        findings = checks.check(t, regenerate=not args.fast)
        counts = checks.summarize(findings)
        if args.json:
            print(json.dumps({"counts": counts, "findings": [f.to_dict() for f in findings]}, indent=1))
        else:
            for f in findings:
                if f.level == "info" and not args.verbose:
                    continue
                print(f"{f.level.upper():7} {f.where}: {f.message}")
            print(f"{len(t.units)} units: {counts['error']} errors, {counts['warning']} warnings, "
                  f"{counts['info']} notes")
        failed = counts["error"] > 0 or (args.strict and counts["warning"] > 0)
        return 1 if failed else 0

    if args.action == "index":
        expected = index.render(t)
        path = t.docs_root / INDEX_FILE
        current = path.read_text(encoding="utf-8") if path.is_file() else None
        if args.check:
            print("up to date" if current == expected else "out of date")
            return 0 if current == expected else 1
        if current != expected:
            paths.write_atomic(path, expected, root=t.repo_root)
            print(f"wrote {t.rel(path)}")
        else:
            print(f"{t.rel(path)} is up to date")
        return 0

    if args.action == "pack":
        p = pack.build(t, args.unit, changing_interface=args.changing_interface, with_code=args.with_code,
                       job_kind=args.job_kind or None, full_neighbours=args.full_neighbours)
        if args.json:
            print(json.dumps(p.to_dict(), indent=1))
        elif args.table:
            print(p.table())
        else:
            sys.stdout.write(p.render())
            print(p.table(), file=sys.stderr)
        if p.tokens > t.config.max_pack_tokens:
            print(f"pack is {p.tokens} tokens; the limit is {t.config.max_pack_tokens} (max_pack_tokens)",
                  file=sys.stderr)
            return 1
        return 0

    if args.action == "show":
        if args.target in t.units:
            unit = t.units[args.target]
            for key, values in (("code_paths", unit.code_paths), ("test_paths", unit.test_paths)):
                for raw in values:
                    print(f"{key}: {raw}")
            return 0
        for label, text, exact in pointers.pointer_text(t.repo_root, pointers.parse(args.target)):
            note = "" if exact else "  (whole file: no symbol support for this language)"
            print(f"# {label}{note}\n{text.rstrip()}\n")
        return 0

    if args.action == "stale":
        rows = []
        for unit in t.walk():
            for f in checks._check_staleness(t, unit):
                rows.append(f.to_dict())
        if args.json:
            print(json.dumps(rows, indent=1))
        else:
            for row in rows:
                print(f"{row['where']}: {row['message']}")
            if not rows:
                print("nothing stale")
        return 0

    if args.action == "ack":
        if not args.units and not args.all:
            raise DocsError("name the units to acknowledge, or pass --all")
        count = 0
        for unit in _select(t, args.units, args.all):
            count += len(ops.ack_unit(t, unit))
        print(f"acknowledged {count} docs")
        return 0

    if args.action == "sync":
        changed: list[str] = []
        sync_failed: list[str] = []
        for unit in _select(t, args.units, False):
            try:
                if ops.sync_unit(t, unit):
                    changed.append(unit.id)
            except DocsError as exc:
                sync_failed.append(unit.id)
                print(f"ERROR   {unit.id}: {exc}", file=sys.stderr)
        print("updated: " + ", ".join(changed) if changed else "interface blocks are up to date")
        return 1 if sync_failed else 0

    raise DocsError(f"unknown action {args.action}")
