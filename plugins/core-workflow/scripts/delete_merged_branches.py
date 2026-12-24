#!/usr/bin/env python3
"""List, and with --delete remove, branches whose pull request GitHub says is merged.

Usage: delete_merged_branches.py [--delete]     (from inside the repo)

The proof for one copy of a branch (local or on origin) is a PR merged into the
default branch whose head commit equals that copy's tip. A squash merge leaves no
ancestry, so this is the only proof used; a branch with a newer commit fails it.
Always kept: the default branch, a branch checked out in any worktree, and a
branch that is the head or base of an open PR. Any git or gh error stops the run
before the next delete.
"""

import argparse
import json
import subprocess
import sys

PR_LIMIT = "1000"


def run(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def pulls(state):
    return json.loads(run("gh", "pr", "list", "--state", state, "--limit", PR_LIMIT,
                          "--json", "number,headRefName,headRefOid,baseRefName"))


def tips(prefix):
    """Branch name -> commit for refs under prefix, without symbolic refs like origin/HEAD."""
    out = run("git", "for-each-ref", "--format=%(refname)%09%(objectname)%09%(symref)", prefix)
    rows = (line.split("\t") for line in out.splitlines())
    return {ref[len(prefix):]: oid for ref, oid, symref in rows if not symref}


def checked_out():
    lines = run("git", "worktree", "list", "--porcelain").splitlines()
    return {line[len("branch refs/heads/"):] for line in lines if line.startswith("branch refs/heads/")}


def reason_to_keep(name, default, worktrees, open_prs):
    if name == default:
        return "default branch"
    if name in worktrees:
        return "checked out in a worktree"
    for pr in open_prs:
        if name in (pr["headRefName"], pr["baseRefName"]):
            return f"used by open PR #{pr['number']}"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--delete", action="store_true", help="delete the proven branches")
    args = parser.parse_args()

    run("git", "fetch", "--prune", "origin")
    default = json.loads(run("gh", "repo", "view", "--json", "defaultBranchRef"))["defaultBranchRef"]["name"]
    merged = {(pr["headRefName"], pr["headRefOid"]): pr["number"]
              for pr in pulls("merged") if pr["baseRefName"] == default}
    open_prs, worktrees = pulls("open"), checked_out()

    for where, prefix in (("local", "refs/heads/"), ("remote", "refs/remotes/origin/")):
        for name, oid in sorted(tips(prefix).items()):
            label = f"{where:<6} {name}"
            keep = reason_to_keep(name, default, worktrees, open_prs)
            number = merged.get((name, oid))
            if keep or number is None:
                print(f"keep   {label}: {keep or 'no merged PR ends at this commit'}")
                continue
            if args.delete and where == "local":
                run("git", "branch", "-D", "--", name)
            elif args.delete:
                # The lease makes origin refuse if someone pushed since the fetch.
                run("git", "push", f"--force-with-lease=refs/heads/{name}:{oid}",
                    "origin", f":refs/heads/{name}")
            print(f"{'gone  ' if args.delete else 'delete'} {label}: merged in PR #{number} ({oid[:9]})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as err:
        sys.exit(f"stopped: {' '.join(err.cmd)} failed: {err.stderr.strip()}")
    except (ValueError, KeyError, TypeError) as err:
        sys.exit(f"stopped: unexpected gh answer: {err!r}")
