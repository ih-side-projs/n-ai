"""Store-backed project commands: ``nai project create``.

The v1 ``nai`` command builds a ``Workspace`` without a database.  This module
adds the Store-backed entry point so ``--output-dir``/``NAI_OUTPUT_ROOT`` feed
the deterministic layout (``<output_root>/<project-slug>/``).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import paths
from .langs import support as language_support
from .store import Store, StoreError


def _read_brief(args: argparse.Namespace) -> str:
    if args.brief_file:
        return Path(args.brief_file).expanduser().read_text(encoding="utf-8")
    if args.brief == "-":
        return sys.stdin.read()
    return args.brief or ""


def create_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="nai project create", description="Create a Store-backed project.")
    parser.add_argument("name", help="Project name")
    parser.add_argument("--brief", default="", help="Project brief text ('-' reads stdin)")
    parser.add_argument("--brief-file", default=None, help="Read the brief from this file")
    parser.add_argument("--output-dir", default=None,
                        help="Base directory for the project (default: NAI_OUTPUT_ROOT or ./outputs)")
    parser.add_argument("--language", default=None, choices=language_support.supported_languages(),
                        help="Project language (one per project; default: python)")
    parser.add_argument("--db", default=".nai/nai.sqlite3", help="Store database path")
    parser.add_argument("--json", action="store_true", help="Print the project as JSON")
    args = parser.parse_args(argv)

    try:
        brief = _read_brief(args)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    settings = {"language": args.language} if args.language else None
    try:
        with Store(Path(args.db).expanduser()) as store:
            project_id = store.create_project(
                args.name, brief, output_root=args.output_dir, settings=settings,
            )
            project = store.get_project(project_id)
    except (paths.LayoutError, StoreError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(project, indent=2, sort_keys=True))
    else:
        print(f"created {project['name']} ({project_id})")
        print(f"language:     {(project.get('settings') or {}).get('language', '')}")
        print(f"project root: {project['workspace_path']}")
        print(f"output root:  {project['output_root']}")
    return 0


def import_main(argv: list[str]) -> int:
    """`nai project import PATH`: deterministic ingest of a repository's unit docs (see nai.docs.ingest)."""
    parser = argparse.ArgumentParser(
        prog="nai project import",
        description="Import a local repository that already has unit docs (docs/units or specs). "
                    "The repository is read, never written; the project starts paused.")
    parser.add_argument("path", help="Local repository directory (no URLs)")
    parser.add_argument("--root", default=None, help="Docs root relative to the repository (default: docs/units, then specs)")
    parser.add_argument("--name", default=None, help="Project name (default: the project unit's title)")
    parser.add_argument("--output-dir", default=None, help="Where N-AI keeps its own project directory")
    parser.add_argument("--db", default=".nai/nai.sqlite3", help="Store database path")
    parser.add_argument("--dry-run", action="store_true", help="Validate and show what would change; write nothing")
    parser.add_argument("--json", action="store_true", help="Print the full report as JSON")
    args = parser.parse_args(argv)

    from .docs import ingest

    try:
        with Store(Path(args.db).expanduser()) as store:
            report = ingest.import_repo(store, args.path, docs_root=args.root, name=args.name,
                                        output_root=args.output_dir, dry_run=args.dry_run)
    except (paths.LayoutError, StoreError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    else:
        print(report.summary())
        if report.proposal:
            print("non-conforming docs (not imported; map them into unit docs, e.g. with `nai docs scaffold`):")
            for item in report.proposal:
                print(f"  {item}")
    return 0 if report.ok else 1


def project_main(argv: list[str]) -> int:
    argv = list(argv)
    if not argv or argv[0] in {"-h", "--help"}:
        print("usage: nai project create <name> [options]\n       nai project import <path> [options]")
        return 0 if argv else 2
    command, rest = argv[0], argv[1:]
    if command == "create":
        return create_main(rest)
    if command == "import":
        return import_main(rest)
    print(f"error: unknown project command: {command}", file=sys.stderr)
    return 2
