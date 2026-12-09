"""Tests for gitdust.report — table, JSON and summary rendering."""

from __future__ import annotations

import json

from gitdust.git import RepoStatus
from gitdust.report import render_json, render_summary, render_table


def _status(name: str, **kwargs) -> RepoStatus:
    return RepoStatus(path=f"/code/{name}", name=name, **kwargs)


def test_table_lists_every_repo() -> None:
    rows = render_table(
        [_status("alpha", branch="main"), _status("beta", branch="dev", dirty_files=2)],
        colour=False,
    )
    assert "alpha" in rows and "beta" in rows
    assert "main" in rows and "dev" in rows
    assert "clean" in rows and "dirty 2" in rows


def test_table_dirty_only_hides_clean_repos() -> None:
    rows = render_table(
        [_status("alpha", branch="main"), _status("beta", branch="dev", dirty_files=2)],
        colour=False,
        show_all=False,
    )
    assert "beta" in rows
    assert "alpha" not in rows


def test_table_empty_when_all_clean_and_dirty_only() -> None:
    rows = render_table([_status("alpha", branch="main")], colour=False, show_all=False)
    assert "clean" in rows.lower()


def test_table_shows_error_status() -> None:
    rows = render_table(
        [_status("broken", branch="", error="fatal: not a git repository")],
        colour=False,
    )
    assert "error: fatal: not a git repository" in rows


def test_json_output_parses_and_has_stable_keys() -> None:
    out = render_json(
        [
            _status("alpha", branch="main"),
            _status("beta", branch="dev", ahead=2, behind=1, untracked_files=3),
        ]
    )
    docs = json.loads(out)
    assert len(docs) == 2
    assert docs[0]["name"] == "alpha"
    assert docs[0]["clean"] is True
    assert docs[1]["ahead"] == 2
    assert docs[1]["behind"] == 1
    assert docs[1]["untracked_files"] == 3
    assert docs[1]["summary"] == "untracked 3 · ahead 2 · behind 1 · no upstream"


def test_summary_counts() -> None:
    text = render_summary(
        [
            _status("a"),
            _status("b", dirty_files=1),
            _status("c", error="boom"),
        ],
        colour=False,
    )
    assert "3 repos scanned" in text
    assert "2 need attention" in text
    assert "1 clean" in text
    assert "1 errored" in text


def test_summary_singular_repo() -> None:
    text = render_summary([_status("a")], colour=False)
    assert text.startswith("1 repo scanned")
