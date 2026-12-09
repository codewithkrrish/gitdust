"""Command-line entry point for gitdust.

Exit codes (so scripts and CI can use it):
    0  every repo found is clean
    1  at least one repo needs attention (or errored while being checked)
    2  gitdust itself couldn't run — bad path, missing git, bad flags
"""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .git import GitNotFoundError, RepoStatus, inspect_repo
from .report import eprint, render_json, render_summary, render_table
from .scan import ScanError, find_repos

EXIT_CLEAN = 0
EXIT_ATTENTION = 1
EXIT_ERROR = 2

DEFAULT_DEPTH = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gitdust",
        description=(
            "Scan a folder tree for git repos and report which ones need "
            "attention — dirty files, untracked files, unpushed commits, "
            "or commits behind upstream. Read-only: it never touches a repo."
        ),
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="folder to scan (default: current directory)",
    )
    parser.add_argument(
        "--depth",
        type=int,
        default=DEFAULT_DEPTH,
        metavar="N",
        help=f"how many levels below PATH to look for repos (default: {DEFAULT_DEPTH})",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="NAME",
        help="skip directories with this name (repeatable, e.g. --exclude work)",
    )
    parser.add_argument(
        "--dirty-only",
        action="store_true",
        help="only list repos that need attention",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print machine-readable JSON instead of a table",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="disable coloured output even on a terminal",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="warn about directories skipped for permission reasons",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"gitdust {__version__}",
    )
    return parser


def _wants_colour(no_color: bool) -> bool:
    return not no_color and sys.stdout.isatty()


def _check_git_available() -> bool:
    try:
        from .git import _git_executable

        _git_executable()
        return True
    except GitNotFoundError as exc:
        eprint(f"gitdust: {exc}")
        return False


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.depth < 1:
        eprint("gitdust: --depth must be at least 1")
        return EXIT_ERROR

    if not _check_git_available():
        return EXIT_ERROR

    def on_skip(path: str) -> None:
        if args.verbose:
            eprint(f"gitdust: skipped unreadable directory: {path}")

    try:
        repo_paths = find_repos(
            args.path,
            depth=args.depth,
            extra_excludes=tuple(args.exclude),
            on_skip=on_skip,
        )
    except ScanError as exc:
        eprint(f"gitdust: {exc}")
        return EXIT_ERROR

    statuses: list[RepoStatus] = [
        inspect_repo(path, os.path.basename(path.rstrip(os.sep)) or path)
        for path in repo_paths
    ]

    colour = _wants_colour(args.no_color)

    if args.json:
        print(render_json(statuses))
    else:
        if not statuses:
            print("No git repos found.")
        else:
            print(render_table(statuses, colour=colour, show_all=not args.dirty_only))
            print()
            print(render_summary(statuses, colour=colour))

    return EXIT_ATTENTION if any(s.needs_attention for s in statuses) else EXIT_CLEAN


if __name__ == "__main__":
    sys.exit(main())
