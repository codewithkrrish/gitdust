# gitdust

**Which of my git repos actually need attention?**

I keep a lot of repos lying around — side projects, experiments, half-finished ideas. Every few weeks I'd open one and find uncommitted changes from a month ago, or realise I never pushed a fix, or that a repo was three commits behind its remote. So I wrote a tiny tool that answers the question in one command: scan a folder, list every repo in it, and flag the ones that need me.

```text
$ gitdust ~/code

REPO        BRANCH  STATUS
----------  ------  -------------------------------
dotfiles    main    dirty 2 · untracked 1
novadodge   main    ahead 3
old-blog    main    behind 5
pixelpress  main    clean
theme-lab   dev     stashed 1 · no upstream

5 repos scanned · 4 need attention · 1 clean
```

That's the whole pitch. One command, no setup, and it never touches your repos — it only reads them.

## Install

gitdust needs Python 3.9+ and the `git` binary on your PATH. No other dependencies.

```bash
pip install git+https://github.com/codewithkrrish/gitdust.git
```

Or clone it and run it from the folder:

```bash
git clone https://github.com/codewithkrrish/gitdust.git
cd gitdust
pip install -e .
```

## Usage

```bash
gitdust [PATH] [OPTIONS]
```

`PATH` defaults to the current directory. gitdust walks the tree looking for folders that contain a `.git` entry, checks each one, and prints a table.

| Flag | What it does |
| --- | --- |
| `--depth N` | How many levels below `PATH` to look for repos (default: 3) |
| `--exclude NAME` | Skip directories with this name (repeatable) |
| `--dirty-only` | Only list repos that need attention |
| `--json` | Print machine-readable JSON instead of a table |
| `--no-color` | Disable coloured output |
| `-v`, `--verbose` | Warn about directories skipped for permission reasons |
| `--version` | Print the version |

### Exit codes

gitdust is built to be used in scripts and CI, so the exit code means something:

| Code | Meaning |
| --- | --- |
| `0` | Every repo found is clean |
| `1` | At least one repo needs attention |
| `2` | gitdust itself couldn't run (bad path, missing git, bad flags) |

```bash
# a morning check you can put in a cron job or a shell alias
gitdust ~/code --dirty-only || echo "you have repos to look at"
```

### JSON output

```bash
gitdust ~/code --json
```

```json
[
  {
    "path": "/home/krrish/code/dotfiles",
    "name": "dotfiles",
    "branch": "main",
    "detached": false,
    "clean": false,
    "dirty_files": 2,
    "untracked_files": 1,
    "ahead": 0,
    "behind": 0,
    "stashed": 0,
    "has_upstream": true,
    "has_commits": true,
    "error": null,
    "summary": "dirty 2 · untracked 1"
  }
]
```

### What counts as "needs attention"

- **dirty** — tracked files modified or staged but not committed
- **untracked** — new files git hasn't seen yet
- **ahead** — commits the remote doesn't have yet (unpushed work)
- **behind** — commits on the remote you haven't pulled
- **stashed** — stashes sitting around, easy to forget
- **no upstream** — a repo with commits but no remote configured (shown for information, not counted as dirty — plenty of local-only repos are fine like that)
- **error** — git itself failed on the repo (corrupt `.git`, locked index). gitdust reports it and moves on instead of dying mid-scan.

## How it works

For each repo, gitdust runs three read-only git commands and nothing else:

1. `git status --porcelain=v1 -b` — dirty/untracked files, branch, and the ahead/behind counts from the header
2. `git rev-list --count HEAD` — only when the upstream branch is gone (cloned an empty repo, never pushed), to count unpushed commits
3. `git stash list` — stash count

It never runs `commit`, `push`, `pull`, `fetch`, `stash`, or anything that writes. Your repos are exactly as dusty after the scan as they were before it.

A few scanning choices worth knowing:

- Once a folder is a repo, gitdust doesn't look inside it — nested repos are skipped, not double-counted.
- It skips the usual junk drawers by default (`node_modules`, `.venv`, `venv`, `__pycache__`, `.cache`, `target`, ...) and hidden directories, so scanning your home folder doesn't take forever. Point it directly at a folder to scan inside it anyway.
- Unreadable directories are skipped with a warning in verbose mode, not a crash.

## Limitations

Honest ones, since this is a small tool:

- **Behind counts use your last fetch.** gitdust doesn't fetch (that would write to your repos and hit the network), so "behind 0" means "behind 0 as of the last time you fetched". Run `git fetch` first if you want fresh numbers — or use `--json` in a script that fetches first.
- **It doesn't fix anything.** That's deliberate. It tells you where the dust is; you decide what to do with it.
- **It needs the git binary.** If git isn't installed, gitdust says so and exits 2.
- **It scans by folder name, not by magic.** A repo buried six levels deep with `--depth 3` won't be found. Raise the depth if your layout is deep.

## Project structure

```text
gitdust/
├── gitdust/
│   ├── __init__.py    # version
│   ├── cli.py         # argument parsing, exit codes
│   ├── git.py         # git commands + status parsing
│   ├── report.py      # table / JSON / summary rendering
│   └── scan.py        # finding repos in a folder tree
├── tests/
│   ├── test_cli.py
│   ├── test_git.py
│   ├── test_report.py
│   └── test_scan.py
└── pyproject.toml
```

Tests use real git repos in temp directories — run them with:

```bash
pip install pytest
python -m pytest
```

## License

MIT — see [LICENSE](LICENSE).

## Author

Built by [Krrish](https://github.com/codewithkrrish) — I got tired of discovering unpushed work a month too late.
