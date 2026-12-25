#!/usr/bin/env python3
"""List, and with --delete remove, branches whose pull request GitHub says is merged.

Usage: delete_merged_branches.py [--delete]     (from inside the repo)

The proof for one copy of a branch (local or on origin) is a PR merged into the
default branch whose head commit equals that copy's tip. A squash merge leaves no
ancestry, so this is the only proof used; a branch with a newer commit fails it.
Always kept: the default branch, a long-lived branch (by name, or because other
PRs were merged into it), a branch checked out in any worktree, one that is the
head or base of an open PR, and the origin copy of a local branch that is kept.
A gh or push error stops the run before the next delete.
"""

import argparse
import json
import re
import subprocess
import sys

PR_LIMIT = 1000
LONG_LIVED = re.compile(r"(main|master|trunk|dev|develop|development|staging|stage|production|prod"
                        r"|next|gh-pages)|(release|hotfix|support)([/-].*)?")


def run(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def pulls(repo, state):
    found = json.loads(run("gh", "pr", "list", "--repo", repo, "--state", state, "--limit", str(PR_LIMIT),
                           "--json", "number,headRefName,headRefOid,baseRefName"))
    if state == "open" and len(found) >= PR_LIMIT:
        raise ValueError(f"{PR_LIMIT} or more open PRs, cannot check them all")
    return found


def tips(prefix):
    """Branch name -> commit for refs under prefix, without symbolic refs like origin/HEAD."""
    out = run("git", "for-each-ref", "--format=%(refname)%09%(objectname)%09%(symref)", prefix)
    rows = (line.split("\t") for line in out.splitlines())
    return {ref[len(prefix):]: oid for ref, oid, symref in rows if not symref}


def protected_names(repo, merged):
    """Name -> reason, for branches no merged PR can make deletable."""
    keep = {pr["baseRefName"]: "PRs were merged into it" for pr in merged}
    for line in run("git", "worktree", "list", "--porcelain").splitlines():
        if line.startswith("branch refs/heads/"):
            keep[line[len("branch refs/heads/"):]] = "checked out in a worktree"
    for pr in pulls(repo, "open"):
        for name in (pr["headRefName"], pr["baseRefName"]):
            keep[name] = f"used by open PR #{pr['number']}"
    origin_head = run("git", "for-each-ref", "--format=%(symref)", "refs/remotes/origin/HEAD").strip()
    if origin_head:
        keep[origin_head[len("refs/remotes/origin/"):]] = "default branch"
    return keep


def delete_local(name, oid):
    """None when deleted, else why it was kept."""
    try:
        out = run("git", "branch", "-D", "--", name)
    except subprocess.CalledProcessError as err:
        return f"git refused: {err.stderr.strip()}"
    was = re.search(r"\(was ([0-9a-f]+)\)", out)
    if was and not oid.startswith(was.group(1)):
        # A commit landed after the check: put the branch back where it was.
        run("git", "branch", "--", name, was.group(1))
        return "a new commit landed during the run"
    return None


def delete_remote(name, oid):
    # The lease makes origin refuse if someone pushed since the fetch.
    run("git", "push", f"--force-with-lease=refs/heads/{name}:{oid}", "origin", f":refs/heads/{name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--delete", action="store_true", help="delete the proven branches")
    args = parser.parse_args()

    run("git", "fetch", "--prune", "origin")
    # Ask about the repo we delete from: in a fork, gh alone may pick the upstream.
    repo = run("git", "remote", "get-url", "origin").strip()
    default = json.loads(run("gh", "repo", "view", repo, "--json", "defaultBranchRef"))["defaultBranchRef"]["name"]
    merged = pulls(repo, "merged")
    proof = {(pr["headRefName"], pr["headRefOid"]): pr["number"]
             for pr in merged if pr["baseRefName"] == default}
    keep = {**protected_names(repo, merged), default: "default branch"}

    for where, prefix in (("local", "refs/heads/"), ("remote", "refs/remotes/origin/")):
        for name, oid in sorted(tips(prefix).items()):
            label = f"{where:<6} {name}"
            number = proof.get((name, oid))
            reason = keep.get(name) or ("long-lived branch name" if LONG_LIVED.fullmatch(name) else None)
            if reason is None and number is None:
                reason = "no merged PR ends at this commit"
            if reason is None and args.delete:
                reason = delete_local(name, oid) if where == "local" else delete_remote(name, oid)
            if reason:
                print(f"keep   {label}: {reason}")
                if where == "local":
                    keep.setdefault(name, "its local copy is kept")
                continue
            print(f"{'gone  ' if args.delete else 'delete'} {label}: merged in PR #{number} ({oid[:9]})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as err:
        sys.exit(f"stopped: {' '.join(err.cmd)} failed: {err.stderr.strip()}")
    except OSError as err:
        sys.exit(f"stopped: {err}")
    except (ValueError, KeyError, TypeError) as err:
        sys.exit(f"stopped: unexpected gh answer: {err!r}")
