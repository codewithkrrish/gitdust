"""Thin wrapper around the git binary.

Everything in here is read-only on purpose: the only git commands gitdust
ever runs are status, rev-list and stash list. If a repo is broken enough
that even those fail, we surface a clear error instead of crashing.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass

# A repo on a slow disk or a huge monorepo can take a moment; 30s is generous
# enough that a healthy repo never trips it, short enough that one stuck repo
# doesn't freeze a whole scan.
GIT_TIMEOUT_SECONDS = 30


class GitError(Exception):
    """Something went wrong talking to git for one repo."""


class GitNotFoundError(GitError):
    """The git binary isn't on PATH at all."""


@dataclass
class RepoStatus:
    """Everything gitdust knows about one repo after inspecting it."""

    path: str
    name: str
    branch: str = ""
    detached: bool = False
    dirty_files: int = 0          # tracked files modified or staged
    untracked_files: int = 0
    ahead: int = 0                # commits the upstream doesn't have
    behind: int = 0               # commits we don't have yet
    stashed: int = 0
    has_upstream: bool = False
    upstream_gone: bool = False   # upstream branch was deleted / never pushed
    has_commits: bool = True
    error: str = ""               # set when git itself failed on this repo

    @property
    def is_clean(self) -> bool:
        """Clean means: nothing to commit, nothing to push, nothing to pull."""
        return (
            not self.error
            and self.dirty_files == 0
            and self.untracked_files == 0
            and self.ahead == 0
            and self.behind == 0
            and self.stashed == 0
        )

    @property
    def needs_attention(self) -> bool:
        return not self.is_clean

    @property
    def summary(self) -> str:
        """One-line human summary, e.g. 'dirty 2 · untracked 1 · ahead 3'."""
        if self.error:
            return f"error: {self.error}"
        if self.is_clean:
            return "clean"
        bits: list[str] = []
        if self.dirty_files:
            bits.append(f"dirty {self.dirty_files}")
        if self.untracked_files:
            bits.append(f"untracked {self.untracked_files}")
        if self.ahead:
            bits.append(f"ahead {self.ahead}")
        if self.behind:
            bits.append(f"behind {self.behind}")
        if self.stashed:
            bits.append(f"stashed {self.stashed}")
        if not self.has_upstream and self.has_commits:
            bits.append("no upstream")
        return " · ".join(bits)


def _git_executable() -> str:
    git = shutil.which("git")
    if git is None:
        raise GitNotFoundError(
            "git isn't installed or isn't on PATH — gitdust needs it to "
            "inspect repos. Install git and try again."
        )
    return git


def run_git(repo_path: str, args: list[str]) -> str:
    """Run a read-only git command inside *repo_path*, return its stdout.

    Raises GitNotFoundError when git is missing, GitError when git itself
    fails (corrupt repo, locked index, timeout, ...).
    """
    git = _git_executable()
    try:
        proc = subprocess.run(
            [git, "-C", repo_path, *args],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise GitError(f"timed out after {GIT_TIMEOUT_SECONDS}s")
    except OSError as exc:
        raise GitError(f"couldn't run git: {exc}")
    if proc.returncode != 0:
        # git's stderr is usually already a decent human message; keep the
        # first line so a corrupt repo doesn't flood the table.
        first_line = (proc.stderr or proc.stdout or "git failed").strip().splitlines()[0]
        raise GitError(first_line)
    return proc.stdout


def _parse_status_branch(line: str, status: RepoStatus) -> None:
    """Parse the '## ...' header line of `git status --porcelain=v1 -b`.

    The header already carries the ahead/behind counts when an upstream is
    configured, e.g. `## main...origin/main [ahead 1, behind 2]`, so we read
    them here instead of running a second git command. When the upstream
    branch is gone (typical after cloning an empty repo and committing),
    the header says `[gone]` — every local commit is then ahead.
    """
    header = line[3:] if line.startswith("## ") else line
    if header.startswith("No commits yet on "):
        status.has_commits = False
        status.branch = header[len("No commits yet on "):].strip()
        return
    if header.startswith("HEAD (no branch)"):
        status.detached = True
        status.branch = "HEAD"
        return
    # "main...origin/main [ahead 1, behind 2]" or just "main"
    branch_part = header.split("...", 1)[0]
    status.branch = branch_part
    status.has_upstream = "..." in header
    if "[gone]" in header:
        status.upstream_gone = True
        return
    bracket = header[header.find("[") + 1:header.find("]")] if "[" in header else ""
    for part in bracket.split(","):
        part = part.strip()
        if part.startswith("ahead "):
            status.ahead = int(part[len("ahead "):])
        elif part.startswith("behind "):
            status.behind = int(part[len("behind "):])


def inspect_repo(path: str, name: str) -> RepoStatus:
    """Build a RepoStatus for the repo at *path*.

    Never raises for a single bad repo: git failures are recorded on the
    status itself so the scan can keep going and report the problem.
    """
    status = RepoStatus(path=path, name=name)
    try:
        porcelain = run_git(path, ["status", "--porcelain=v1", "-b"])
    except GitError as exc:
        status.error = str(exc)
        return status

    lines = porcelain.splitlines()
    if not lines:
        # A repo with zero output and no header is odd, but treat it as
        # clean rather than inventing a problem.
        return status

    _parse_status_branch(lines[0], status)

    for line in lines[1:]:
        if len(line) < 3:
            continue
        code = line[:2]
        if code == "??":
            status.untracked_files += 1
        elif code.strip():
            # Any staged (X) or unstaged (Y) change marker counts as dirty.
            # Renames show as "R " — still one changed file.
            status.dirty_files += 1

    if status.has_commits and status.upstream_gone:
        # Upstream never existed (cloned an empty repo, never pushed): every
        # local commit is ahead, nothing can be behind.
        try:
            status.ahead = int(run_git(path, ["rev-list", "--count", "HEAD"]).strip())
        except (GitError, ValueError):
            status.has_upstream = False

    try:
        stash = run_git(path, ["stash", "list"])
        status.stashed = len([ln for ln in stash.splitlines() if ln.strip()])
    except GitError:
        # Stash list failing is rare; ignore it rather than erroring the repo.
        status.stashed = 0

    return status
