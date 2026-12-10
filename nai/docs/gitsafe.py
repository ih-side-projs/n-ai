"""Git operations on a repository N-AI does not trust (import and adopt).

A local repository can carry configuration that makes even read-only git commands execute code:
``core.fsmonitor`` (run on ``git status``), clean/smudge/process filters, ``diff.*.textconv``,
``include.path`` pulling in other files, hooks (``reference-transaction`` runs on branch creation). So:

1. The repository's own ``.git/config`` is parsed by N-AI (as text, without git) and refused when it sets
   any key that names a program or includes other configuration.
2. Every git command runs through the execution seam with hooks and fsmonitor disabled on the command
   line (which overrides repository config), no network, no credential helpers and no prompts.
3. Only N-AI's own fixed argv is ever run; nothing from the repository is executed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .model import DocsError

#: Repository-config keys that name a program to run or pull in other config. Matched case-insensitively
#: against "section.key" or "section.subsection.key" (subsection names are opaque).
_DANGEROUS = (
    r"core\.fsmonitor", r"core\.hookspath", r"core\.sshcommand", r"core\.gitproxy", r"core\.pager",
    r"core\.editor", r"core\.askpass", r"core\.worktree", r"sequence\.editor", r"gpg\..*program",
    r"filter\..*\.(clean|smudge|process)", r"diff\..*\.(textconv|command)", r"merge\..*\.driver",
    r"include\.path", r"includeif\..*\.path", r"credential\..*", r"uploadpack\..*", r"receive\..*",
    r"protocol\..*", r"http\..*", r"url\..*\.(insteadof|pushinsteadof)", r"alias\..*", r"pager\..*",
)
_DANGEROUS_RE = re.compile(r"^(?:" + "|".join(_DANGEROUS) + r")$", re.I)

HARDENING = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "protocol.allow=never",
             "-c", "credential.helper=", "-c", "core.pager=cat")
MAX_CONFIG_BYTES = 64 * 1024


@dataclass(frozen=True)
class RepoState:
    is_git: bool
    head: str = ""           # commit sha ("" for an empty repository)
    branch: str = ""         # current branch name ("" when detached)
    dirty: bool = False


def _config_keys(text: str) -> list[str]:
    """Keys of a git config file in "section.subsection.key" form (enough to recognise dangerous keys)."""
    keys: list[str] = []
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        m = re.match(r'^\[\s*([A-Za-z0-9.-]+)(?:\s+"((?:[^"\\]|\\.)*)")?\s*\]', line)
        if m:
            section = m.group(1).lower() + (f".{m.group(2)}" if m.group(2) is not None else "")
            rest = line[m.end():].strip()
            if not rest or rest[0] in "#;":
                continue
            line = rest
        name = re.match(r"^([A-Za-z][A-Za-z0-9-]*)", line)
        if name and section:
            keys.append(f"{section}.{name.group(1).lower()}")
    return keys


def git_dir(repo: Path) -> Path | None:
    """The repository's git directory: ``.git/`` or the target of a ``.git`` file (``gitdir: ...``)."""
    dot = repo / ".git"
    if dot.is_dir() and not dot.is_symlink():
        return dot
    if dot.is_file() and not dot.is_symlink():
        text = dot.read_text(encoding="utf-8", errors="replace").strip()
        if text.startswith("gitdir:"):
            target = Path(text[len("gitdir:"):].strip())
            return (target if target.is_absolute() else (repo / target)).resolve()
    if dot.is_symlink():
        raise DocsError(".git is a symlink; refusing to treat this repository as trusted")
    return None


def dangerous_config(repo: Path) -> list[str]:
    """Dangerous keys set in the repository's own config (``config`` and ``config.worktree``)."""
    gdir = git_dir(repo)
    if gdir is None:
        return []
    found: list[str] = []
    for name in ("config", "config.worktree"):
        path = gdir / name
        if not path.is_file():
            continue
        if path.stat().st_size > MAX_CONFIG_BYTES:
            found.append(f"{name}: larger than {MAX_CONFIG_BYTES // 1024} KiB")
            continue
        for key in _config_keys(path.read_text(encoding="utf-8", errors="replace")):
            if _DANGEROUS_RE.match(key):
                found.append(f"{name}: {key}")
    return sorted(set(found))


def _git(repo: Path, *args: str, timeout: float = 60, output_cap: int | None = None) -> tuple[int, str]:
    from ..exec import PHASE_RUN, LocalTarget

    target = LocalTarget(repo, default_timeout=timeout)
    try:
        result = target.run(["git", *HARDENING, "-C", str(repo), *args], cwd=str(repo), timeout=timeout,
                            env_overrides={"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"},
                            output_cap=output_cap, phase=PHASE_RUN)
    finally:
        target.close()
    return result.exit_code, result.output


def inspect(repo: Path) -> RepoState:
    """Git state of *repo*, after refusing dangerous repository config."""
    if git_dir(repo) is None:
        return RepoState(is_git=False)
    bad = dangerous_config(repo)
    if bad:
        raise DocsError("repository config sets keys that can run programs; refusing to run git on it: "
                        + ", ".join(bad))
    rc, out = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    head = out.strip() if rc == 0 else ""
    rc, out = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = out.strip() if rc == 0 else ""
    rc, out = _git(repo, "status", "--porcelain=v1", "--untracked-files=normal", "--ignore-submodules=all")
    if rc != 0:
        raise DocsError(f"git status failed: {out.strip()[:200]}")
    return RepoState(is_git=True, head=head, branch=branch, dirty=bool(out.strip()))


def ensure_branch(repo: Path, name: str, at: str) -> bool:
    """Create branch *name* at commit *at* without checking it out. Returns True if it was created."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}", name) or ".." in name or name.endswith((".lock", "/")):
        raise DocsError(f"invalid branch name {name!r}")
    if not re.fullmatch(r"[0-9a-f]{40,64}", at):
        raise DocsError(f"invalid commit {at!r}")
    rc, _ = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}")
    if rc == 0:
        return False
    rc, out = _git(repo, "branch", "--no-track", name, at)
    if rc != 0:
        raise DocsError(f"could not create branch {name}: {out.strip()[:200]}")
    return True


#: A revision may not start with "-" (it would be read as an option) or contain whitespace.
_REV_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/~^-]{0,199}$")
#: One doc is at most 256 KiB (``tree.MAX_DOC_BYTES``); the capture cap leaves room for git's own noise.
_DOC_CAP = 320 * 1024


def resolve_revision(repo: Path, rev: str) -> str:
    """The full commit sha of *rev* in *repo*, or ``DocsError`` (never a branch or tag name)."""
    if not _REV_RE.match(rev) or ".." in rev:
        raise DocsError(f"invalid revision {rev!r}")
    rc, out = _git(repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    sha = out.strip()
    if rc != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", sha):
        raise DocsError(f"revision {rev!r} is not a commit in {repo}")
    return sha


def docs_at(repo: Path, rev: str, subdir: str = "", *, max_files: int = 5000) -> dict[str, str]:
    """``{path relative to repo: text}`` of the ``*.md`` files under *subdir* at commit *rev*.

    Read-only object reads through the execution seam: no checkout, no filters, no hooks. A revision that
    names a file with a colon in its path is refused rather than guessed at (``rev:path`` syntax).
    """
    prefix = subdir.strip("/")
    argv = ["ls-tree", "-r", "-z", "--name-only", rev] + (["--", prefix] if prefix else [])
    rc, out = _git(repo, *argv, output_cap=8 * 1024 * 1024)
    if rc != 0:
        raise DocsError(f"git ls-tree failed for {rev}: {out.strip()[:200]}")
    paths = sorted(p for p in out.split("\0") if p.endswith(".md"))
    if len(paths) > max_files:
        raise DocsError(f"more than {max_files} markdown files under {prefix or '.'} at {rev}")
    files: dict[str, str] = {}
    for path in paths:
        if ":" in path or path.startswith("-"):
            raise DocsError(f"refusing a path that git would read as a revision or an option: {path!r}")
        rc, text = _git(repo, "show", f"{rev}:{path}", output_cap=_DOC_CAP)
        if rc != 0:
            raise DocsError(f"git show {rev}:{path} failed: {text.strip()[:200]}")
        files[path] = text
    return files
