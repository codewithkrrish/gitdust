"""Tests for gitdust.git — repo inspection against real git repos.

These use a real git binary in tmp dirs, because parsing `git status`
output is exactly the part that has to be right. They assume `git` is on
PATH (gitdust itself requires it too).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from gitdust.git import GitNotFoundError, inspect_repo, run_git


def git(*args: str, cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    )
    return proc.stdout


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A clean repo with one committed file on branch main."""
    path = tmp_path / "myrepo"
    path.mkdir()
    git("init", "-b", "main", cwd=path)
    git("config", "user.email", "test@example.com", cwd=path)
    git("config", "user.name", "Test", cwd=path)
    (path / "hello.txt").write_text("hello\n")
    git("add", ".", cwd=path)
    git("commit", "-m", "first", cwd=path)
    return path


@pytest.fixture()
def bare_remote(tmp_path: Path) -> Path:
    """An empty bare repo to clone from / push to (default branch main)."""
    path = tmp_path / "remote.git"
    git("init", "--bare", "-b", "main", str(path), cwd=tmp_path)
    return path


def test_clean_repo(repo: Path) -> None:
    status = inspect_repo(str(repo), "myrepo")
    assert status.is_clean
    assert status.branch == "main"
    assert status.summary == "clean"
    assert status.ahead == 0 and status.behind == 0
    assert not status.has_upstream  # no remote configured


def test_dirty_tracked_file(repo: Path) -> None:
    (repo / "hello.txt").write_text("changed\n")
    status = inspect_repo(str(repo), "myrepo")
    assert status.dirty_files == 1
    assert status.needs_attention
    assert "dirty 1" in status.summary


def test_staged_file_counts_as_dirty(repo: Path) -> None:
    (repo / "hello.txt").write_text("changed\n")
    git("add", "hello.txt", cwd=repo)
    status = inspect_repo(str(repo), "myrepo")
    assert status.dirty_files == 1


def test_untracked_file(repo: Path) -> None:
    (repo / "notes.txt").write_text("scratch\n")
    status = inspect_repo(str(repo), "myrepo")
    assert status.untracked_files == 1
    assert "untracked 1" in status.summary


def test_empty_repo_has_no_commits(tmp_path: Path) -> None:
    path = tmp_path / "empty"
    path.mkdir()
    git("init", "-b", "main", cwd=path)
    status = inspect_repo(str(path), "empty")
    assert not status.has_commits
    assert status.branch == "main"
    # No commits, nothing to compare — not an error, just nothing yet.
    assert status.is_clean


def test_ahead_of_upstream(tmp_path: Path, bare_remote: Path) -> None:
    clone = tmp_path / "clone"
    git("clone", str(bare_remote), str(clone), cwd=tmp_path)
    git("config", "user.email", "test@example.com", cwd=clone)
    git("config", "user.name", "Test", cwd=clone)
    (clone / "a.txt").write_text("a\n")
    git("add", ".", cwd=clone)
    git("commit", "-m", "one", cwd=clone)
    # Not pushed: one commit ahead of the (empty) upstream.
    status = inspect_repo(str(clone), "clone")
    assert status.ahead == 1
    assert status.behind == 0
    assert "ahead 1" in status.summary


def test_behind_upstream(tmp_path: Path, bare_remote: Path) -> None:
    clone = tmp_path / "clone"
    git("clone", str(bare_remote), str(clone), cwd=tmp_path)
    git("config", "user.email", "test@example.com", cwd=clone)
    git("config", "user.name", "Test", cwd=clone)
    (clone / "a.txt").write_text("a\n")
    git("add", ".", cwd=clone)
    git("commit", "-m", "one", cwd=clone)
    git("push", "-u", "origin", "main", cwd=clone)

    # A second clone adds a commit upstream; the first clone falls behind.
    other = tmp_path / "other"
    git("clone", str(bare_remote), str(other), cwd=tmp_path)
    git("config", "user.email", "test@example.com", cwd=other)
    git("config", "user.name", "Test", cwd=other)
    (other / "b.txt").write_text("b\n")
    git("add", ".", cwd=other)
    git("commit", "-m", "two", cwd=other)
    git("push", cwd=other)

    git("fetch", cwd=clone)
    status = inspect_repo(str(clone), "clone")
    assert status.behind == 1
    assert "behind 1" in status.summary


def test_stash_is_reported(repo: Path) -> None:
    (repo / "hello.txt").write_text("wip\n")
    git("stash", "push", "-m", "wip", cwd=repo)
    status = inspect_repo(str(repo), "myrepo")
    assert status.stashed == 1
    assert status.dirty_files == 0  # stashing cleaned the tree
    assert "stashed 1" in status.summary


def test_detached_head(repo: Path) -> None:
    git("checkout", "--detach", "HEAD", cwd=repo)
    status = inspect_repo(str(repo), "myrepo")
    assert status.detached
    assert status.branch == "HEAD"


def test_corrupt_repo_reports_error_not_crash(tmp_path: Path) -> None:
    # A .git directory with nothing inside: git fails, gitdust must not.
    path = tmp_path / "broken"
    (path / ".git").mkdir(parents=True)
    status = inspect_repo(str(path), "broken")
    assert status.error
    assert status.needs_attention
    assert status.summary.startswith("error:")


def test_run_git_missing_binary(monkeypatch: pytest.MonkeyPatch, repo: Path) -> None:
    monkeypatch.setattr("gitdust.git.shutil.which", lambda _: None)
    with pytest.raises(GitNotFoundError):
        run_git(str(repo), ["status"])


def test_run_git_bad_ref_raises_helpful_error(repo: Path) -> None:
    with pytest.raises(Exception, match="fatal"):
        run_git(str(repo), ["rev-parse", "--verify", "refs/heads/does-not-exist"])
    # sanity: a real command still works
    assert "true" in run_git(str(repo), ["rev-parse", "--is-inside-work-tree"])
