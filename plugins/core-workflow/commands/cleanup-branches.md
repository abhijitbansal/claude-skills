---
description: Inventory merged, stale and worktree-held branches (local and remote), print one table with merge proof, and hand over one delete line per branch. Never deletes on its own.
argument-hint: [optional base branch, default: the repo's default branch]
---

You are running the branch cleanup inventory. Deleting branches is irreversible
(agent-autonomy item 5), so this command inventories, proves, and hands over.
It never deletes a branch itself, and it never touches a branch or worktree that
another session may be using.

**Base branch:** `$ARGUMENTS`. Empty means the repo's default branch (read it
with `gh repo view --json defaultBranchRef -q .defaultBranchRef.name`, falling
back to `main`). If `$ARGUMENTS` is more than one word, or names a branch that
does not exist, stop and say the accepted form: no argument, or one branch
name.

## Step 1 — Inventory (read-only)

Run each as its own plain command, from the repo root:

1. `git fetch --all --prune` — drops remote refs that no longer exist.
2. `git branch --format='%(refname:short) %(committerdate:short)'` — local
   branches.
3. `git branch -r --format='%(refname:short) %(committerdate:short)'` — remote
   branches.
4. `git worktree list --porcelain` — every worktree and the branch it holds.
5. `git branch --merged origin/<base>` — branches fully merged by ancestry.
6. `gh pr list --state merged --limit 200 --json number,headRefName,headRefOid,mergedAt`
   — branches whose PR merged. This is the proof for squash and rebase merges,
   which ancestry cannot see. A matching branch name alone is not proof: a
   name can be reused, or take new commits after its PR merged. Count it as
   `squash PR #N` only when the tip of that copy of the branch (local
   `git rev-parse <branch>`, remote `git rev-parse origin/<branch>`) equals the
   PR's `headRefOid`, or when `git log --after=<mergedAt> --oneline
   origin/<base>..<branch>` (swap in `origin/<branch>` for the remote copy) is
   empty. If neither holds, that copy has commits the PR never merged: the proof
   is `NONE`. Judge the local and remote copies separately.
7. For a branch with no merged PR and no ancestry proof,
   `git diff --stat origin/<base> <branch>`. An empty diff means its content is
   already in the base. Anything else is unmerged work.

## Step 2 — One table

Print a single table, one row per branch, columns: `branch`, `where` (local,
remote, both), `proof` (`ancestor`, `squash PR #N` with the tip check from Step 1.6 passed,
`empty diff`, or `NONE`),
`worktree` (path or `-`), `last commit`. Sort `NONE` rows last.

Mark each row **eligible** only if the proof is not `NONE` and all of these hold:

- it is not the base branch, not the current branch and not `HEAD`;
- it is not held by any worktree. A worktree entry under `.claude/worktrees/`
  may belong to a live session: list it, never touch it;
- it has no open PR (`gh pr list --state open --head <branch>` is empty).

Rows with proof `NONE` are reported as unmerged work and are never offered for
deletion.

## Step 3 — Hand over one line

Print one line for the user to run with the `!` prefix: every delete joined with
`&&`, the branches of one kind merged into one command, and the Step 4 prune at
the end. Never a list of separate `!` lines:

```text
! cd <repo root> && git branch -d <a> <b> && git branch -D <c> && git push origin --delete <a> <c> && git fetch --all --prune && git worktree prune
```

Use `-d` for `ancestor` proof. A squash-merged branch is not an ancestor, so
`-d` refuses it; use `git branch -D` for `squash PR #N` and `empty diff` rows
and say why in the table. Name a branch in `git push origin --delete` only when
it exists on the remote. Leave out a part that has no branches.

If the user asks you to run them instead, the eligible list in the table is
the approval: run each delete as one plain command per call. If a hook holds or
blocks a delete, do not retry, loop, or work around it: hand over one `&&` line
holding only the blocked deletes and the prune.

## Step 4 — Finish

When the deletes ran yourself, run `git fetch --all --prune` and
`git worktree prune`. Either way, report what is left. Do not run `git worktree remove`
on anything: removing a worktree is the owner's call.

## Hard rules

- Never delete without a printed proof for that branch in the table.
- Never delete the base branch, the current branch, a branch held by a worktree
  or a branch with an open PR.
- Never batch deletes into a loop, a variable or a script file to get past a
  hook.
- Never rewrite or force-push anything.
