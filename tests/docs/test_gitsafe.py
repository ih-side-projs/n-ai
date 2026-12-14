"""Unit tests for ``nai.docs.gitsafe``: config parsing, dangerous-key detection and branch creation.

The import path treats a local repository as untrusted (design section 9.3), so these tests pin the
seams that keep ``git`` itself from running repository-supplied programs.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from nai.docs import gitsafe
from nai.docs.model import DocsError

GIT = shutil.which("git")
needs_git = pytest.mark.skipif(GIT is None, reason="git is required for this test")


# --------------------------------------------------------------------------- helpers
def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def _init_repo(root: Path) -> Path:
    repo = root / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "-m", "init")
    return repo


def _append_config(repo: Path, text: str) -> None:
    with (repo / ".git" / "config").open("a", encoding="utf-8") as handle:
        handle.write("\n" + text)


# --------------------------------------------------------------------------- _config_keys
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", []),
        ("[core]\n\tbare = false\n", ["core.bare"]),
        ('[remote "origin"]\n\turl = https://example.invalid/x\n', ["remote.origin.url"]),
        ("[Core]\n\tFSMonitor = /tmp/monitor\n", ["core.fsmonitor"]),
        ("[a]\n\tb = 1\n# comment\n; another\n", ["a.b"]),
        ("[core] fsmonitor = /tmp/monitor\n", ["core.fsmonitor"]),
        ('[filter "a.b"]\n\tclean = touch /tmp/x\n', ["filter.a.b.clean"]),
        ('[includeIf "gitdir:/work"]\n\tpath = /tmp/evil\n', ["includeif.gitdir:/work.path"]),
        ("[alias]\n\tst = !touch /tmp/x\n", ["alias.st"]),
        ("[user]\n\tname = A\n\temail = a@b\n", ["user.name", "user.email"]),
    ],
)
def test_config_keys_parsing(text: str, expected: list[str]) -> None:
    assert gitsafe._config_keys(text) == expected


def test_config_keys_are_case_insensitive() -> None:
    assert gitsafe._config_keys("[CoRe]\n\tFSMONITOR = x\n") == ["core.fsmonitor"]


# --------------------------------------------------------------------------- dangerous_config
def test_dangerous_config_on_a_non_repository_is_empty(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / ".git").write_text("not a gitdir pointer\n", encoding="utf-8")
    assert gitsafe.dangerous_config(plain) == []


@needs_git
@pytest.mark.parametrize(
    ("snippet", "key"),
    [
        ("[core]\n\tfsmonitor = touch /tmp/x\n", "core.fsmonitor"),
        ("[core]\n\thooksPath = /tmp/hooks\n", "core.hookspath"),
        ('[filter "x"]\n\tclean = touch /tmp/x\n', "filter.x.clean"),
        ('[filter "x"]\n\tsmudge = touch /tmp/x\n', "filter.x.smudge"),
        ('[diff "d"]\n\ttextconv = touch /tmp/x\n', "diff.d.textconv"),
        ("[include]\n\tpath = /tmp/evil\n", "include.path"),
        ('[includeIf "gitdir:/work"]\n\tpath = /tmp/evil\n', "includeif.gitdir:/work.path"),
        ("[credential]\n\thelper = /tmp/evil\n", "credential.helper"),
        ("[http]\n\tproxy = /tmp/evil\n", "http.proxy"),
        ("[core]\n\tsshCommand = /tmp/evil\n", "core.sshcommand"),
        ("[alias]\n\tst = !touch /tmp/x\n", "alias.st"),
        ("[pager]\n\tlog = /tmp/evil\n", "pager.log"),
    ],
)
def test_dangerous_config_flags_each_program_key(tmp_path: Path, snippet: str, key: str) -> None:
    repo = _init_repo(tmp_path)
    _append_config(repo, snippet)
    found = gitsafe.dangerous_config(repo)
    assert any(key in item for item in found), found


@needs_git
def test_dangerous_config_accepts_benign_keys(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _append_config(repo, "[user]\n\tname = A\n\temail = a@b\n[core]\n\tautocrlf = input\n")
    assert gitsafe.dangerous_config(repo) == []


@needs_git
def test_dangerous_config_rejects_an_oversized_config(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _append_config(repo, "#" + "x" * (gitsafe.MAX_CONFIG_BYTES + 1) + "\n")
    found = gitsafe.dangerous_config(repo)
    assert found and "larger than" in found[0]


# --------------------------------------------------------------------------- git_dir
@needs_git
def test_git_dir_reads_a_gitdir_file(tmp_path: Path) -> None:
    real = tmp_path / "realgit"
    repo = tmp_path / "wt"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "--separate-git-dir", str(real), str(repo)], check=True,
                   capture_output=True)
    assert gitsafe.git_dir(repo) == real.resolve()


@needs_git
def test_git_dir_refuses_a_symlink(tmp_path: Path) -> None:
    real = tmp_path / "realgit"
    repo = _init_repo(tmp_path)
    (repo / ".git").rename(real)
    (repo / ".git").symlink_to(real)
    with pytest.raises(DocsError, match="symlink"):
        gitsafe.git_dir(repo)


# --------------------------------------------------------------------------- ensure_branch
@needs_git
@pytest.mark.parametrize("name", ["../x", "a..b", "x.lock", "-rf", "a b", "x/", ""])
def test_ensure_branch_rejects_bad_names(tmp_path: Path, name: str) -> None:
    repo = _init_repo(tmp_path)
    with pytest.raises(DocsError, match="invalid branch name"):
        gitsafe.ensure_branch(repo, name, _git(repo, "rev-parse", "HEAD"))


@needs_git
@pytest.mark.parametrize("sha", ["abc", "z" * 40, "A" * 40, "", "0" * 39])
def test_ensure_branch_rejects_bad_shas(tmp_path: Path, sha: str) -> None:
    repo = _init_repo(tmp_path)
    with pytest.raises(DocsError, match="invalid commit"):
        gitsafe.ensure_branch(repo, "nai/import-test", sha)


@needs_git
def test_ensure_branch_creates_once_and_never_moves_head(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    head = _git(repo, "rev-parse", "HEAD")
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")

    assert gitsafe.ensure_branch(repo, "nai/import-test", head) is True
    assert _git(repo, "rev-parse", "--verify", "refs/heads/nai/import-test") == head
    assert _git(repo, "rev-parse", "HEAD") == head
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == branch

    assert gitsafe.ensure_branch(repo, "nai/import-test", head) is False
    assert _git(repo, "rev-parse", "HEAD") == head
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == branch


# --------------------------------------------------------------------------- inspect
@needs_git
def test_inspect_reports_head_branch_and_dirty(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    state = gitsafe.inspect(repo)
    assert state.is_git is True
    assert state.head == _git(repo, "rev-parse", "HEAD")
    assert state.branch == _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    assert state.dirty is False

    (repo / "a.txt").write_text("changed\n", encoding="utf-8")
    assert gitsafe.inspect(repo).dirty is True


@needs_git
def test_inspect_refuses_dangerous_config_without_running_git(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    marker = tmp_path / "PWNED-inspect"
    _append_config(repo, f"[core]\n\tfsmonitor = touch {marker}\n")
    with pytest.raises(DocsError, match="core.fsmonitor"):
        gitsafe.inspect(repo)
    assert not marker.exists()
