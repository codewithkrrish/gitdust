"""Find git repos under a root directory.

A directory counts as a repo when it contains a `.git` entry — a directory
for a normal repo, a file for worktrees and submodules (git stores the real
gitdir path inside it, and plain `git -C` handles that fine).

Rules that keep a scan fast and honest:
- once a directory is a repo, don't descend into it (nested repos are
  skipped, not double-counted);
- never descend into `.git` itself;
- skip the usual junk drawers (node_modules, venvs, caches) unless the user
  says otherwise with --exclude;
- unreadable directories are skipped, not fatal — a scan of $HOME shouldn't
  die on one locked folder.
"""

from __future__ import annotations

import os

# Drawers that are never repos themselves and are far too big to walk.
# Users can still scan inside one explicitly by pointing at it directly.
DEFAULT_EXCLUDES = frozenset(
    {
        "node_modules",
        ".venv",
        "venv",
        ".tox",
        "__pycache__",
        ".cache",
        ".npm",
        ".cargo",
        "target",
    }
)


class ScanError(Exception):
    """The scan root itself is unusable (missing, not a directory, ...)."""


def is_repo(path: str) -> bool:
    """True when *path* looks like a git working tree."""
    git_entry = os.path.join(path, ".git")
    return os.path.isdir(git_entry) or os.path.isfile(git_entry)


def find_repos(
    root: str,
    depth: int = 3,
    extra_excludes: tuple[str, ...] = (),
    on_skip: object = None,
) -> list[str]:
    """Return the repo roots found under *root*, sorted by path.

    *depth* is how many levels below the root to look (depth 1 = the root's
    immediate children). *on_skip*, when given, is called with the path of
    each directory skipped for permission reasons — the CLI wires it to a
    verbose warning.
    """
    if not os.path.exists(root):
        raise ScanError(f"no such directory: {root}")
    if not os.path.isdir(root):
        raise ScanError(f"not a directory: {root}")
    if depth < 1:
        raise ScanError("--depth must be at least 1")

    excludes = set(DEFAULT_EXCLUDES) | set(extra_excludes)
    found: list[str] = []

    def _walk(directory: str, level: int) -> None:
        # level 1 = the root itself. A repo sitting directly at the root
        # still counts even though there's nothing "below" it to scan.
        if is_repo(directory):
            found.append(directory)
            return
        if level > depth:
            return
        try:
            entries = list(os.scandir(directory))
        except PermissionError:
            if callable(on_skip):
                on_skip(directory)
            return
        except OSError:
            # Vanished mid-scan, broken symlink, etc. — skip quietly.
            return
        for entry in entries:
            if not entry.is_dir(follow_symlinks=False):
                continue
            name = entry.name
            if name == ".git" or name in excludes:
                continue
            if name.startswith(".") and name not in (".git",):
                # Hidden directories (like .config) are almost never where
                # someone keeps repos; skipping them keeps home-dir scans
                # from crawling every dotfolder. A repo directly inside one
                # is still found if the user points at it.
                continue
            _walk(entry.path, level + 1)

    _walk(os.path.abspath(root), 1)
    return sorted(found)
