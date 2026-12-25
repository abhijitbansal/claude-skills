# session-compass

A Claude Code mod. See what a session has done, what it is doing, what comes next and
what is waiting on you, without scrolling back or asking.

```
Cubby · worktrees/claude-mods (feat/session-mods) · PR #42 needs review · Goal: Ship the session mods · 4/6 · ! Approve design · Now: Pane · Next: Review · 7 artifacts
```

## What it adds

### Compass band

Up to two lines above the prompt:
`repo · worktree (branch) · PR · Goal · 4/6 · ! waiting (+N) · Now · Next · N artifacts`.
`Now` is the current plan step, or `step` with no plan. `Next` is the following plan
step, or `next` with no plan or no following step.

- It is always up, from the moment the session starts, and updates as the goal, step
  and artifacts change. Only a survey on screen takes its place, or you hide it (below). After
  `/clear` or a resume it is blank until the next prompt or tool call opens the new session's record.
- **Two lines.** It stays on one line while it fits, dropping optional segments first.
  Otherwise it wraps onto a second line at a space or at a ` · ` separator. When two
  lines cannot hold everything and there is a position, a waiting item or a next step,
  line one keeps repo, branch and goal, and line two keeps the position, what waits on
  you, Now and Next, shortening Now, then Waiting, then Next. From 100 columns up all
  of them stay visible, though a very long repo or branch name can push the goal off
  line one. Cuts end in `…`.
- **Open pull request.** When the branch has one, the band names it after the branch with what
  decides its next move: `draft`, `has conflicts`, `changes requested`, `checks failing`,
  `checks running`, `needs review`, `blocked` (behind its base, or held by a branch rule),
  `ready to merge`, or `open` while GitHub has yet to say.
  It shows for a pull request made in any session or on the web, and goes away at the first look
  after it is merged or closed. It is looked up at the start, after a commit, push, branch change
  or `gh pr` command, after a turn (at most once a minute), and once a minute for up to an hour
  while checks run; an idle session does not look otherwise. A worktree with no branch
  checked out uses the pushed branch at its HEAD, else the one it last pushed to. Needs the `gh`
  CLI, signed in, and a remote named `origin` whose URL names its host (not an ssh alias); without them nothing is shown. Pull requests from
  a fork are not shown.
- **Status behind.** After a pull request, or 3 commits, with no `compass_status` call,
  the band and pane say `status behind` and the pane dims Now, Next and Waiting.
- **Full text.** When line two is cut, it ends in `▸ /compass more` (`▸ more` on narrow
  terminals; nothing under 24 columns). Press it, or type `/compass more`, to show the
  repo, worktree, branch, goal, pull request with its URL, the newest 5 done steps, Now, Next and every waiting
  item, wrapped and unshortened. Press `▾ fold` or type `/compass more` again to fold
  it. `/compass more` works even when nothing is cut. An expanded band
  taller than the space above the prompt scrolls: focus it with ctrl+x tab.
- **Hide.** `/compass hide` removes the band until the goal changes (a `compass_status`
  call with a different `goal`). `/compass show` brings it back at once. A hidden band
  and an expanded band are kept for this session only: they are not stored, so they do
  not carry into another session.
- With no goal set, it shows your first prompt dimmed and `(no goal set)`.
- Narrow terminals drop the artifact count, then shorten the worktree path; only when
  the goal still does not fit on one line does the band take a second line.
  Widths are counted in terminal cells, so wide characters cannot overflow a line.
- Outside a branch (no branch name) the `(branch)` part is left out.

### `/compass` pane

`/compass` with no argument opens the pane. `/compass more`, `hide` and `show` drive the
band (above); any other argument is refused with the accepted list.

`/compass` asks for a 50-column pane. It is a tab beside any other open pane (a file
tree, say): the host shows one pane at a time.

- **This session** tab: repo, worktree and branch; goal; the open pull request (press it to
  copy its URL); plan position; how long ago
  the status was set; then the timeline:
  - **Done**: the newest 8 history rows (`▸ N earlier` unfolds the rest, up to 30
    kept), each with the commits, pushes, PRs and files made while it ran.
  - **Now**, with how long it has run and the current `step`.
  - **Next**: the plan steps after the current one, plus `next` as a note; or `next`.
  - **Waiting on you**.

  Below the timeline is every artifact, grouped as
  Published artifacts, Files sent, Documents, Commits, Pushes and Pull requests.
  Press an entry to copy it (URL for artifacts and PRs, path for files and documents,
  the commit sha as the Bash tool reports it, branch name for pushes).
- **All sessions** tab: the other recorded sessions, most recently active first, up to
  50. Press a row to copy `cd <worktree> && claude --resume <id>`.

### `compass_status` tool

The model sees it as `mcp__session-compass__compass_status` with optional `goal`,
`step` and `next` strings, plus:

- `plan`: the major steps of the job, up to 7, 48 characters each, all different.
- `at`: the plan step in progress, from 1; plan length + 1 means all done. A first plan
  without it starts at 1. A changed plan must come with `at`, or the call is refused.
- `waiting`: up to 3 things the person must do, 60 characters each.

A short standing reminder in the prompt asks Claude to call it when the goal or phase
changes. A field left out keeps its value; an empty string or list clears it; a call
with no field is refused. The reply carries the position, for example
`ok · 4/6 · next: Sidebar pane`. A session already open picks up the new fields after
a compaction or in a new conversation.

### How history rows are made

- With a plan, a row starts when the current step's text changes. Steps jumped over,
  and the earlier steps of a first plan, are logged as done. A step reworded in place
  renames the row; a replaced plan logs nothing extra.
- Without a plan, a row starts when `step` changes.
- While no status was ever sent, each prompt of 20 characters or more that you type
  between turns (not a slash command) starts a row.
- Rows are filed oldest first; the log keeps 30. History does not carry across `/clear`.

The tool is for the main session only: a subagent's call is refused.

The record follows the session id. After `/clear` or a resume the session goes on under
a new id; the next prompt, tool call or `compass_status` opens the record for that id
(a resumed session gets its stored goal and artifacts back).

## What counts as an artifact

Captured automatically from successful tool calls:

- `Artifact` publishes (claude.ai URLs; opens, reads and lists are ignored).
- `SendUserFile` deliveries (attachments that uploaded without error).
- `Write` of an `.html`, `.md`, `.pdf`, `.png`, `.svg`, `.mp4`, `.gif` or `.webm` file
  under `.scratch/`, `docs/`, `reports/` or `test-checklists/`, or under a Claude
  scratchpad directory.
- Output of a portable-artifacts builder (`make-explainer`, `make-diagram`,
  `make-dashboard`, `make-motion`, `make-scene`) whose `scripts/build.mjs` or
  `scripts/render.mjs` runs through Bash: the path on its `wrote <path>` line, its
  `file://` line or its `--json` `out` field (and, for `make-motion` render, its bare
  output path line), when the file has one of the extensions above. Any folder counts
  here. A command that only lists or searches a make-* folder records nothing.
- Git commits, pushes and created pull requests, as reported by the Bash tool. Pull
  requests are told apart by URL, so `#12` in two repos is two entries.

A git `checkout`, `switch`, `worktree`, `commit` or `push` (also as `git -C <dir> …`),
`gh pr checkout`, or an `EnterWorktree` / `ExitWorktree` call from the main session also
refreshes the recorded worktree and branch. A subagent's do not.

## Install

```
/plugin marketplace add abhijitbansal/claude-skills
/plugin install session-compass@claude-skills
```

## Limits

Goal 80 characters, step and next 60, 7 plan steps of 48, 3 waiting items of 60, 30
history rows, 100 artifacts per session, 50 sessions. Longer text is truncated; too
many plan steps or waiting items are refused; past the other caps the oldest entries
are dropped.

## Data

Records live in the plugin's local store and the plugin makes no model calls. One thing
leaves the machine: `gh pr list` asks GitHub for the open pull request of the current branch,
only for a branch that was already pushed to `origin`, and only that repo. The answer is not stored.
The store keeps the first 80 characters of a session's first prompt, worktree paths, commit
subjects and artifact URLs until the session ages out of the 50-session cap. Until a session first
reports a status it also keeps an excerpt (48 characters) of each typed prompt as a history
row, up to 30, and those rows stay after the status arrives. Do not paste secrets into
prompts.

## Develop

```
claude plugin validate plugins/session-compass
claude plugin test plugins/session-compass
claude --plugin-dir plugins/session-compass      # lays .claude-plugin/types (gitignored)
npx -y -p typescript@5.6.3 tsc -p plugins/session-compass
```
