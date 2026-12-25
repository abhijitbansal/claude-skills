#!/usr/bin/env python3
"""Say whether a PR needs the slow macOS steps of .github/workflows/test.yml.

Prints `heavy=false` when every file the PR changes is under docs/, site/ or smokejumper/specs/ or is
a top-level .md file other than CLAUDE.md, else `heavy=true`. An empty or unreadable diff is heavy, so a
mistake here costs minutes, never coverage. Ubuntu always runs everything: the
docs have tests of their own.

Usage: docs_only.py BASE_SHA HEAD_SHA   (run inside the git checkout)
"""
import re
import subprocess
import sys

# setup.sh reads the root CLAUDE.md, so that one is code.
DOCS = re.compile(r"(docs|site|smokejumper/specs)/.+|(?!CLAUDE\.md)[^/]+\.md")


def is_docs_only(base, head):
    # --no-renames lists both ends of a move, so code moved into docs/ still counts as code.
    r = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", f"{base}...{head}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(f"docs_only: git diff failed: {r.stderr.strip()}", file=sys.stderr)
        return False
    changed = [p for p in r.stdout.split("\0") if p]
    return bool(changed) and all(DOCS.fullmatch(p) for p in changed)


if __name__ == "__main__":
    print(f"heavy={'false' if is_docs_only(sys.argv[1], sys.argv[2]) else 'true'}")
