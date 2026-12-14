"""Every non-Python file shipped under nai/ must be covered by pyproject package-data (offline).

Editable installs read files straight from the checkout, so a missing package-data glob only shows up
in a wheel. CI's wheel job loads the files from a clean venv; this test catches the omission earlier,
without building anything.
"""
from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

#: Tracked non-.py files under nai/ that are intentionally not shipped (developer docs).
NOT_SHIPPED = {"nai/eval/README.md"}

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]


def _tracked_data_files() -> list[str]:
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "nai"], capture_output=True, text=True, check=False)
    if out.returncode != 0:
        pytest.skip("not a git checkout")
    return sorted(f for f in out.stdout.split() if not f.endswith(".py") and "__pycache__" not in f)


def _covered(rel: str, package_data: dict[str, list[str]]) -> bool:
    for package, globs in package_data.items():
        base = package.replace(".", "/") + "/"
        if not rel.startswith(base):
            continue
        inner = rel[len(base):]
        if any(fnmatch.fnmatchcase(inner, g) for g in globs):
            return True
    return False


def test_every_shipped_data_file_is_in_package_data():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package_data = pyproject["tool"]["setuptools"]["package-data"]
    files = _tracked_data_files()
    assert files, "expected tracked data files under nai/"
    missing = [f for f in files if f not in NOT_SHIPPED and not _covered(f, package_data)]
    assert not missing, f"add these to [tool.setuptools.package-data] in pyproject.toml: {missing}"


def test_not_shipped_list_is_current():
    stale = sorted(NOT_SHIPPED - set(_tracked_data_files()))
    assert not stale, f"remove from NOT_SHIPPED (no longer tracked): {stale}"
