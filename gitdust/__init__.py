"""gitdust — which of my git repos actually need attention?

A read-only scanner: it walks a folder tree, finds git repos, and tells you
which ones are dirty, have unpushed commits, or fell behind their upstream.
It never writes to your repos. No commit, no push, no stash — just reporting.
"""

__version__ = "1.0.0"
