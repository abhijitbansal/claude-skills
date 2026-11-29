# Session Compass timeline — design

Date: 2026-11-28 · Branch: `feat/compass-timeline` · Extends [Session Compass](./2026-10-10-session-compass-mod-design.md)

## Intent

At any point in a session, the owner can see the goal, what has been done, what is
happening now, what is coming up and what is waiting on them, without asking Claude.

Why: the owner keeps asking "what's next" and cannot see what the session has done.

Measured on 2026-11-28 from the transcripts still on disk (regex match over typed
prompts under 300 characters, so some false positives are likely):

- 64 "what's next / what's left / status" asks in 31 sessions.
- 52 of them came after the session had already sent a `next` through `compass_status`.
- 44 of those 52 replies had 3 or more list or table lines (median 11).
- `compass_status`, deduplicated by tool call id: 528 calls in 98 sessions; per
  session median 3, p90 14, max 40.

Today the mod keeps only the latest `goal`, `step` and `next`, and the band does not
draw `next` (only `/compass more` and the pane do). Reading from these numbers
(inference, not measured): one `next` line does not answer the question; a list does. The "reply" counted is
the last three assistant text blocks of the following turn, not one message.

## Goals

1. A docked timeline: Goal, Done, Now, Next, Waiting on you.
2. "Coming up" is a list of several steps, reported by Claude.
3. History survives: earlier steps are no longer overwritten.
4. The key facts stay visible while another pane holds the dock.
5. A session where Claude never reports still shows a history.

## Non-goals

- A background or on-demand model summarizer. The mod keeps making no model calls.
- Reading plan documents, `ExitPlanMode`, task tools or savvy-progress.
- Carrying history across `/clear`. The new session id starts empty, as today.
- Fixing the blank band after an in-process resume (existing limit).
- Timelines in the All sessions tab, editing from the pane, desktop widget form.
- A pane that opens itself, or any change to how filetree docks.

## Anti-goals (a failure even if it works)

- A stale timeline that looks current.
- A history so long or fine-grained that the owner cannot read it at a glance.
- Noticeably slower turns because of extra status calls.

## Constraints

- The dock shows one pane at a time; other panes are tabs. filetree opens its pane
  at session start, so the timeline and the file tree are never both visible.
- A pane docks beside a fullscreen transcript from 110 columns, else sits inline.
- Every `$` call stays in `register.tsx`; atoms are declared there. New pure logic
  goes in its own files.
- A registered tool's result is a string or content blocks, never an object.
- A changed tool description reaches an existing thread only after a new thread or
  a compaction.
- The store holds at most 4 MiB of JSON. Old records must load unchanged.
- CI does not run this mod's tests: the four local gate commands in AGENTS.md apply.

## Approaches

**Sharing the dock** (owner picked A)
- A. A tab beside filetree, opened by `/compass`; the band carries the key facts.
  No dependency on which tab wins. The full timeline is one click away.
- B. The timeline opens itself in front. Whether a mod can reliably win the front
  tab is unverified.
- C. No pane, expanded band only. Smallest, but takes rows from the chat.

**Source of "coming up"** (owner picked A)
- A. Claude reports a plan through `compass_status`. Few extra tokens; can go stale.
- B. Background summarizer. Needs no compliance; adds billed calls and reverses
  "the plugin makes no model calls".
- C. A plus an on-demand "catch up" model call. More to build and test.

**History** (owner picked A)
- A. Reported steps, with commits, PRs and docs filed under them; rows from typed
  prompts when no status was ever sent. Reverses the earlier "no derived-only facts
  line" decision.
- B. Reported steps and artifacts only. C. Reported steps only.

**Packaging** (builder's-side call, not an owner pick): extend `session-compass`.
A second mod would need a second status tool and a second pane.

## Design

### `compass_status` fields

`goal`, `step` and `next` stay as they are. New, all optional:

| Field | Shape | Meaning |
|---|---|---|
| `plan` | string array, at most 7 items, 48 characters each | The major steps of the whole job, in order. `[]` clears the plan and `at`. |
| `at` | integer, 1 to plan length + 1 | The plan step in progress. Length + 1 means all done. |
| `waiting` | string array, at most 3 items, 60 characters each | What needs the owner. `[]` clears it. |

- More than 7 plan items or 3 waiting items, or an `at` out of range or with no
  plan, is refused with a message that names the limit. Blank items are dropped.
  Two plan steps with the same text are refused, because rows are matched by text.
  A field left out keeps its value.
- A new plan sent without `at`: an unchanged plan keeps `at`; if the old current
  item's text is in the new plan, `at` points to it; else, while the old plan was in
  progress and the goal is unchanged, the new plan is taken as a rewording and keeps
  the number (no higher than its length); otherwise `at` is 1.
- Tool description asks for 3 to 7 steps in the owner's words (not Claude's task
  list), the plan once agreed and again only on change, `at` as steps advance,
  `waiting` when the owner must act and `[]` once answered, and sending the call
  with other tool calls rather than as a turn of its own. The standing reminder in
  the prompt names the new fields.
- The result changes from `ok` to one line, for example
  `ok · 4/6 · next: Sidebar pane`, so the position comes back after a compaction.

### History log

The record gains one log of rows, capped at 30, oldest dropped. A row has a title,
a source (`plan`, `status` or `prompt`), a start time and, once closed, an end.
At most one row is open: it is "Now". Closed rows are "Done". Opening a row closes
the open one. Closed rows are never rewritten or removed when the source changes:
prompt rows stay after the first status, and step rows stay after a plan arrives.

The live source is `plan` while a plan exists, else `status` once any status was
sent, else `prompt`. Only the live source opens rows. If no row is open, Now shows
the `step` string without a duration. This covers records written before 0.4.0:
no rows are back-filled on load, and a record with `statusAt` logs no prompts.
If a plan is cleared, the open plan row closes and the next new `step` opens a row.

- **With a plan:** items are identified by text. A row starts when the current
  item's text differs from the open row's title, so moving the same text to another
  position makes no row. One exception: a new plan that keeps `at` at the same
  number and no longer holds the open title is a rewording, so the open row is
  renamed and keeps its start. Closed rows with no duration are back-filled in two
  cases only: a first plan (none existed before the call) logs the items before
  `at`, and a forward jump within an unchanged plan logs the skipped items. A
  replaced plan back-fills nothing, so a reworded re-send (likely after a
  compaction) cannot duplicate Done rows. A skipped item that already has a plan row is not logged again.
  A move backward appends a new row. `step` text does not make rows; it shows as the
  detail line under Now. When `at` is length + 1, the open row closes, and Now on
  the band and in the pane reads `plan done`.
- **Without a plan:** a row starts when the `step` text changes.
- **No status ever sent:** a row starts at each typed prompt of 20 characters or
  more that is not a slash command (title: its first 48 characters, quoted).
  The stored text is what entered after any other hook (a masking mod), and hidden
  prompts and slash commands are skipped.
  Prompt text stops being logged once the first status arrives; rows already
  logged stay. If that first
  status comes before any turn has completed since the open prompt row started,
  the row is removed, so the request that started the work does not show as Done.
  This is the one exception to keeping closed and open rows.
- A goal change keeps earlier rows.
- Artifacts never make rows. A row shows the artifacts whose time falls between
  its start and the next row's start (or its own end, when it is the last row), as
  counts (`3 commits · PR #61`). An artifact is timed from when its tool call
  began, so one made beside a status call is not read as newer than the status.
  Artifacts older than the first row show only in the artifact list. A re-written
  document moves to the later row, because the artifact keeps only its latest time.

### Staleness

The pane always shows how long ago the status was set, as today. A warning
appears only when work has visibly moved on: 3 or more commits, or a pull request,
captured since the last status call. The band and pane then show
`status behind: 3 commits` (or `status behind: PR`), the pane dims Now, Next and
Waiting, and on the band the warning sits right after the position and is never
dropped. The next status call clears it. The thresholds are not measured.

A turn count was rejected: across 2,747 past turn ends that followed a first
status, 66% were 3 or more turns after the latest call and 38% were 10 or more
(transcript replay; some counted turns are notifications, not typed prompts).

### Pane

`/compass` opens it, as today, now asking for 50 columns. "This session":

```
claude-skills (feat/compass-timeline)
Goal  Timeline sidebar: done / now / next
Step 3 of 5
tests 412 ✓ 0 ✗

DONE
 ✓ Brainstorm                            1 doc
 ✓ Spec                                  1 doc
NOW
 ▸ Build timeline log                      14m
   task 4: rows and fold
   1 commit
NEXT
 ○ Sidebar pane
 ○ Review and PR
WAITING ON YOU
 ! Approve the design
ARTIFACTS
 (today's grouped list; press an entry to copy it)
```

- Done shows the newest 8 rows; `▸ N earlier` unfolds the rest.
- With no plan, Next shows the `next` string. With a plan, Next lists the items
  after `at`, then the `next` string as a note if set. With nothing, it reads
  `not reported`, or nothing under Next once the plan is done and `next` is unset.
- Empty Waiting is left out.
- Prompt rows are labelled `DONE (from your prompts)`.
- Test tally and warnings stay as today. The All sessions tab is unchanged.
- At narrow widths drop the right-hand duration and counts column first, then wrap.

### Band

```
repo · worktree (branch) · Goal: … · 4/6 · status behind: PR · ! Approve design · Now: … · Next: … · 7 artifacts · tests
```

- Still at most two lines. `Now` is the current plan item, else `step`. With a
  plan, `Next` is the following plan item, so band and pane agree; the `next`
  string is used when there is no plan or no following item.
- Waiting shows the first item, plus `+N` for the rest.
- Today's fitting rule stays: stay on one line by dropping the artifact count, then
  passing tests, then shortening the worktree path; only then wrap to two lines.
  Repo and branch are never dropped. If two lines cannot hold everything whole and
  there is a position, a waiting item or a Next, the band splits by role: line one
  is repo, worktree, branch and Goal (cut at its end); line two is position,
  warning, Waiting, Now and Next. On line two, Now, then Waiting, then Next are
  shortened, each to no less than 12 cells, and the hint takes its short form. At
  100 columns or more, position, Waiting and Next stay visible with every field at
  its maximum length (a width test proves it). Narrower than that, line two is cut
  at its end. Failing tests and warnings keep their place at the front.
- `/compass more` lists the full goal, the Done titles (newest 5), Now, Next and
  Waiting. `hide` and `show` are unchanged.

### Persistence

New record fields are optional, so old records load with no migration.
`mergeStored` learns them; without that, a failed first read would drop the stored
plan and log on the next save. It takes `plan` and `at` together (current record
first, else stored), `waiting` the same way, and joins both logs by start time,
capped at 30, with only the newest open row left open. The quota-retry trim needs
no change. All log writes go through the existing serial write chain. Subagent
calls stay refused.

### Docs and version

`session-compass` goes to 0.4.0. The README covers the new fields, the log rules
and, under Data, that up to 30 prompt excerpts of 48 characters can be stored for
a session that never reports a status (do not paste secrets into prompts). The
plugin description and any site page that describes the mod are updated to match.

## Verification

- Plugin tests for: field limits and refusals, `at` re-mapping, each row rule,
  artifact filing, the status-behind warning, band drop order at several widths, pane
  views (plan, no plan, no status, plan done), old-record load and `mergeStored`.
- `claude plugin validate`, `claude plugin test`, type check.
- Manual, in a live session: pane tab beside filetree, band at a wide and a narrow
  width, `claude --resume` showing the stored timeline.
- After a week of use: how many new sessions sent a plan, rows per session, and the
  same ask regex. The owner's own report decides whether it worked.

## Risks

- Claude may not send a plan, or sends it at the wrong grain. Only the 7-item cap
  is enforced; the rest rests on the tool description. Visible only in real use.
- "what's next" is sometimes an instruction to carry on. A panel does not replace
  that. A prompt suggestion is a possible later step.

## Calls made without the owner

Check these while reading: the 7 / 3 / 30 / 8-row limits, the status-behind
warning (3 commits or a PR), the 20-character prompt floor, extending the existing mod, no history
across `/clear`, and the rules above for switching row sources and rewording.

## Left to the builder

File layout of the new pure logic, exact wording of the tool description and
reminder, colours and glyphs, test structure, and the phase order in the plan.
