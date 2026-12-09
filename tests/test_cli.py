"""Tests for gitdust.cli — exit codes, flags and error paths."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from gitdust.cli import EXIT_ATTENTION, EXIT_CLEAN, EXIT_ERROR, main


def _init_repo(path: Path, name: str = "repo") -> Path:
    repo = path / name
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True,
                   capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo,
                   check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True,
                   capture_output=True)
    (repo / "f.txt").write_text("x\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True,
                   capture_output=True)
    return repo


def test_clean_tree_exits_zero(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    _init_repo(tmp_path)
    assert main([str(tmp_path), "--no-color"]) == EXIT_CLEAN
    out = capsys.readouterr().out
    assert "clean" in out
    assert "1 repo scanned" in out


def test_dirty_tree_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    repo = _init_repo(tmp_path)
    (repo / "f.txt").write_text("changed\n")
    assert main([str(tmp_path), "--no-color"]) == EXIT_ATTENTION
    out = capsys.readouterr().out
    assert "dirty 1" in out
    assert "1 need attention" in out


def test_no_repos_found_still_exits_zero(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    (tmp_path / "empty").mkdir()
    assert main([str(tmp_path), "--no-color"]) == EXIT_CLEAN
    assert "No git repos found" in capsys.readouterr().out


def test_missing_path_exits_two(capsys: pytest.CaptureFixture) -> None:
    assert main(["/definitely/not/a/real/path", "--no-color"]) == EXIT_ERROR
    assert "no such directory" in capsys.readouterr().err


def test_bad_depth_exits_two() -> None:
    assert main([".", "--depth", "0"]) == EXIT_ERROR


def test_json_flag_outputs_valid_json(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    _init_repo(tmp_path)
    assert main([str(tmp_path), "--json"]) == EXIT_CLEAN
    docs = json.loads(capsys.readouterr().out)
    assert len(docs) == 1
    assert docs[0]["name"] == "repo"
    assert docs[0]["clean"] is True


def test_dirty_only_flag(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    clean = _init_repo(tmp_path, "clean-one")
    dirty = _init_repo(tmp_path, "dirty-one")
    (dirty / "f.txt").write_text("changed\n")
    assert main([str(tmp_path), "--dirty-only", "--no-color"]) == EXIT_ATTENTION
    out = capsys.readouterr().out
    assert "dirty-one" in out
    assert "clean-one" not in out


def test_missing_git_exits_two(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("gitdust.git.shutil.which", lambda _: None)
    assert main(["."]) == EXIT_ERROR
