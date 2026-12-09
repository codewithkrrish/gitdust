"""Render scan results as a table, a JSON document, or a one-line summary.

The table is plain text on purpose — it pipes cleanly into grep, less, and
CI logs. Colours are added only when stdout is a terminal and the user
didn't pass --no-color, and they wrap whole cells so the columns still line
up (ANSI codes never sit inside the measured width).
"""

from __future__ import annotations

import json
import sys

from .git import RepoStatus

RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RESET = "\033[0m"


def _colour(text: str, code: str, enabled: bool) -> str:
    return f"{code}{text}{RESET}" if enabled else text


def _pad(cell: str, width: int) -> str:
    return cell + " " * max(0, width - len(cell))


def render_table(
    statuses: list[RepoStatus], *, colour: bool, show_all: bool = True
) -> str:
    """An aligned table: repo, branch, status. Returns the whole block."""
    rows = [s for s in statuses if show_all or s.needs_attention]
    if not rows:
        return "No repos need attention — everything is clean."

    name_w = max(len("REPO"), max(len(s.name) for s in rows))
    branch_w = max(len("BRANCH"), max(len(s.branch or "-") for s in rows))

    lines = [
        f"{_pad('REPO', name_w)}  {_pad('BRANCH', branch_w)}  STATUS",
        f"{'-' * name_w}  {'-' * branch_w}  {'-' * 6}",
    ]
    for s in rows:
        branch = s.branch or "-"
        status_text = s.summary
        if s.error:
            status_text = _colour(status_text, YELLOW, colour)
        elif s.is_clean:
            status_text = _colour(status_text, GREEN, colour)
        else:
            status_text = _colour(status_text, RED, colour)
        lines.append(
            f"{_pad(s.name, name_w)}  {_pad(branch, branch_w)}  {status_text}"
        )
    return "\n".join(lines)


def render_json(statuses: list[RepoStatus]) -> str:
    """Machine-readable output: one object per repo, keys in a stable order."""
    docs = [
        {
            "path": s.path,
            "name": s.name,
            "branch": s.branch,
            "detached": s.detached,
            "clean": s.is_clean,
            "dirty_files": s.dirty_files,
            "untracked_files": s.untracked_files,
            "ahead": s.ahead,
            "behind": s.behind,
            "stashed": s.stashed,
            "has_upstream": s.has_upstream,
            "has_commits": s.has_commits,
            "error": s.error or None,
            "summary": s.summary,
        }
        for s in statuses
    ]
    return json.dumps(docs, indent=2)


def render_summary(statuses: list[RepoStatus], *, colour: bool) -> str:
    """One line: how many repos, how many need attention, how many clean."""
    total = len(statuses)
    needy = sum(1 for s in statuses if s.needs_attention)
    errored = sum(1 for s in statuses if s.error)
    clean = total - needy
    text = f"{total} repo{'s' if total != 1 else ''} scanned · {needy} need attention · {clean} clean"
    if errored:
        text += f" · {errored} errored"
    if needy:
        return _colour(text, RED, colour)
    return _colour(text, GREEN, colour)


def eprint(message: str) -> None:
    print(message, file=sys.stderr)
