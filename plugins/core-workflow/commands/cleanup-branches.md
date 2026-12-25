---
description: Delete local and remote branches whose pull request GitHub shows as merged, with the proof printed, and list every other branch without touching it.
argument-hint: "[--list to only show what would be deleted]"
---

Clean up merged branches in this repo. The script holds the safety rules; do not
delete a branch any other way.

**Arguments:** `$ARGUMENTS`. Empty, or `--list`. For anything else, stop and say
the accepted forms.

1. Run from the repo root:

   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/delete_merged_branches.py"
   ```

   It fetches, then prints one `delete` or `keep` line per local and remote
   branch, with the PR number that proves the merge or the reason to keep.

2. With `--list`, stop here and show the result. Run it again with `--delete`
   only if the user typed this command, asked for the cleanup, or has a standing
   instruction that lets you delete merged branches. Otherwise show the list and
   ask. It re-checks everything and deletes only a branch whose tip is the head
   of a PR merged into the default branch. The deletes run inside the script, so
   a hook that matches `git branch -D` in the command text does not see them.

3. Run `git worktree prune`, then report in a few lines: what was deleted, and
   what was kept and why. For a kept branch that looks finished (a merged PR but
   newer commits, or no PR at all), say what is on it with
   `git log --oneline origin/<default>..<branch>` and let the user decide.

If a hook or permission check blocks the delete, do not work around it: hand
over one line for the user to run, with the script's real path filled in:
`! cd <repo root> && python3 <absolute path to the script> --delete`.

Never remove a worktree, force-push, or delete a branch the script lists as
`keep`.
