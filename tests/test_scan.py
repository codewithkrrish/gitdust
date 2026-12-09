"""Tests for gitdust.scan — finding repos in a folder tree."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitdust.scan import ScanError, find_repos, is_repo


def _make_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / ".git").mkdir(exist_ok=True)
    return path


def test_finds_repos_at_depth(tmp_path: Path) -> None:
    _make_repo(tmp_path / "a")
    _make_repo(tmp_path / "group" / "b")
    found = find_repos(str(tmp_path), depth=3)
    assert found == sorted([str(tmp_path / "a"), str(tmp_path / "group" / "b")])


def test_root_itself_can_be_a_repo(tmp_path: Path) -> None:
    _make_repo(tmp_path)
    assert find_repos(str(tmp_path), depth=1) == [str(tmp_path)]


def test_depth_limit_is_respected(tmp_path: Path) -> None:
    _make_repo(tmp_path / "l1" / "l2" / "deep")
    assert find_repos(str(tmp_path), depth=2) == []
    assert find_repos(str(tmp_path), depth=3) == [str(tmp_path / "l1" / "l2" / "deep")]


def test_nested_repos_are_not_double_counted(tmp_path: Path) -> None:
    outer = _make_repo(tmp_path / "outer")
    _make_repo(outer / "inner")
    assert find_repos(str(tmp_path), depth=3) == [str(outer)]


def test_exclude_flag_skips_named_dirs(tmp_path: Path) -> None:
    _make_repo(tmp_path / "work" / "a")
    _make_repo(tmp_path / "keep" / "b")
    found = find_repos(str(tmp_path), depth=3, extra_excludes=("work",))
    assert found == [str(tmp_path / "keep" / "b")]


def test_default_excludes_skip_junk_drawers(tmp_path: Path) -> None:
    _make_repo(tmp_path / "node_modules" / "some-package")
    _make_repo(tmp_path / "real")
    assert find_repos(str(tmp_path), depth=3) == [str(tmp_path / "real")]


def test_non_repo_folders_are_ignored(tmp_path: Path) -> None:
    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / "file.txt").write_text("x")
    assert find_repos(str(tmp_path), depth=2) == []


def test_git_file_counts_as_repo(tmp_path: Path) -> None:
    # Worktrees and submodules have a .git *file*, not a directory.
    path = tmp_path / "worktree"
    path.mkdir()
    (path / ".git").write_text("gitdir: /somewhere/else/.git/worktrees/wt\n")
    assert is_repo(str(path))
    assert find_repos(str(tmp_path), depth=2) == [str(path)]


def test_missing_root_raises_scan_error(tmp_path: Path) -> None:
    with pytest.raises(ScanError, match="no such directory"):
        find_repos(str(tmp_path / "does-not-exist"))


def test_file_as_root_raises_scan_error(tmp_path: Path) -> None:
    target = tmp_path / "file.txt"
    target.write_text("x")
    with pytest.raises(ScanError, match="not a directory"):
        find_repos(str(target))


def test_depth_zero_raises_scan_error(tmp_path: Path) -> None:
    with pytest.raises(ScanError, match="--depth"):
        find_repos(str(tmp_path), depth=0)
