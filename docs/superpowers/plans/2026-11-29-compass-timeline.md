# Session Compass Timeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `session-compass` shows a timeline (Done, Now, Next, Waiting on you) in its pane and the key facts in its band.

**Architecture:** `compass_status` gains `plan`, `at` and `waiting`. A new pure module, `hooks/timeline.ts`, turns status changes and typed prompts into a capped row log on the session record. Band and pane stay pure view builders; every `$` call stays in `hooks/register.tsx`.

**Tech Stack:** Claude Code mod (TypeScript, TSX), `claude plugin test`, TypeScript 5.6.3.

**Spec:** `docs/superpowers/specs/2026-11-28-compass-timeline-design.md` (read it; it wins over this plan, and records two rules changed after review).

## Global Constraints

- Paths below are under `plugins/session-compass/`.
- Limits: plan 7 steps of 48 characters; waiting 3 items of 60; log 30 rows; pane shows the newest 8 done rows; prompt rows need 20 characters, titles 48; status-behind at 3 commits or 1 pull request; band split-line floor 12 cells.
- No model calls. No new dependency. Old records load with no migration.
- A registered tool's result is a string. Every record write goes through the existing `queue` chain.
- Every `$` call and every atom stays in `hooks/register.tsx`.
- All stored text from the model or the person goes through `truncate` (strips control characters).
- Immutable updates: return new records and arrays.
- Gates (from the repo root): `claude plugin validate plugins/session-compass`, `claude plugin test plugins/session-compass` (baseline 153 pass), `npx -y -p typescript@5.6.3 tsc -p plugins/session-compass`.
- Commit trailer, exactly: `Co-Authored-By: Claude <noreply@anthropic.com>`.
- An existing test changes only where the spec changes the behaviour it asserts; say which and why in the commit body.

## Review Focus

1. A plan re-sent reworded after a compaction must not duplicate Done rows (Task 1).
2. Every field at maximum length at 100 columns must keep position, Waiting and Next visible (Task 3).
3. A record written by 0.3.1 (a `step`, no `log`) must load, show Now from `step` and log no prompts (Tasks 1, 2).
4. Newlines or ESC in a plan or waiting item must never reach the terminal (Task 1).
5. Wrong types from the model (`plan` as a string, `at: "2"`) must not throw (Task 2).

---

### Task 1: Status fields and the row log (pure)

**Files:**
- Modify: `types/index.d.ts`, `hooks/record.ts`
- Create: `hooks/timeline.ts`
- Test: `tests/timeline.test.ts` (new), `tests/record.test.ts`

**Interfaces (produces):**

```ts
// types/index.d.ts
export type Row = { title: string; source: 'plan' | 'status' | 'prompt'; startedAt: number; endedAt?: number; isFresh?: true }
// SessionRecord gains: plan?: string[]; at?: number; waiting?: string[]; log?: Row[]
// PluginState['session-compass'] gains: earlier: boolean

// record.ts
// LIMITS gains: planSteps 7, planStep 48, waitingItems 3, waitingItem 60, rows 30, shownRows 8, promptMin 20, promptTitle 48, behindCommits 3
export type StatusInput = { goal?: string; step?: string; next?: string; plan?: string[]; at?: number; waiting?: string[] }
// applyStatus keeps its signature; it now validates the new fields and sets log via advanceLog

// timeline.ts
export function advanceLog(prev: SessionRecord, next: SessionRecord, now: number): Row[]
export function addPromptRow(rec: SessionRecord, text: string, now: number): SessionRecord
export function endTurn(rec: SessionRecord): SessionRecord          // drops isFresh
export function mergeLogs(a: readonly Row[], b: readonly Row[]): Row[]
export function openRow(rec: SessionRecord): Row | undefined        // the row with no endedAt
export function position(rec: SessionRecord): string | undefined    // '4/6' | 'plan done' | undefined
export function nowText(rec: SessionRecord): string | undefined     // plan item, 'plan done', else step
export function nextText(rec: SessionRecord): string | undefined    // following plan item, else next
export function statusBehind(rec: SessionRecord): string | undefined // 'status behind: PR' | 'status behind: N commits'
export function statusReply(rec: SessionRecord): string             // 'ok', 'ok · 4/6 · next: Sidebar pane'
export function rowCounts(rec: SessionRecord, index: number): string // artifacts in [row.startedAt, nextRow.startedAt)
```

Row rules: exactly as the spec's "History log" section. A back-filled row has `endedAt === startedAt`. The log is oldest first, cut with `slice(-30)`. `rowCounts` order and words: `2 commits · 1 push · PR #61 · 1 doc · 1 file · 1 artifact`.

Validation messages (return `{ error }`, record unchanged):
`compass_status: plan takes at most 7 steps` · `compass_status: plan steps must differ` · `compass_status: waiting takes at most 3 items` · `compass_status: at needs a plan` · `compass_status: at must be a whole number from 1 to <len+1>`. The no-field message lists `goal, step, next, plan, at, waiting`.

- [ ] **Step 1: Write the failing tests** in `tests/timeline.test.ts`. Shared helpers:

```ts
const base = newRecord('s', { repo: 'r', worktree: '/w', branch: 'b' }, 0)
const send = (rec: SessionRecord, input: StatusInput, now: number) => {
  const out = applyStatus(rec, input, now)
  if ('error' in out) throw new Error(out.error)
  return out
}
const shape = (r: SessionRecord) => (r.log ?? []).map(x => [x.title, x.endedAt === undefined ? 'open' : 'done'])
const ABC = ['A', 'B', 'C']

test('a first plan back-fills the items before at', () => {
  expect(shape(send(base, { plan: ABC, at: 3 }, 10))).toEqual([['A', 'done'], ['B', 'done'], ['C', 'open']])
})
test('a forward jump in an unchanged plan logs the skipped items', () => {
  expect(shape(send(send(base, { plan: ABC }, 1), { at: 3 }, 2))).toEqual([['A', 'done'], ['B', 'done'], ['C', 'open']])
})
test('a reworded re-send renames the open row and duplicates nothing', () => {
  const r = send(send(base, { plan: ABC, at: 3 }, 1), { plan: ['A2', 'B2', 'C2'], at: 3 }, 9)
  expect(shape(r)).toEqual([['A', 'done'], ['B', 'done'], ['C2', 'open']])
  expect(openRow(r)?.startedAt).toBe(1)
})
test('moving the same text to another position makes no row', () => {
  const r = send(send(base, { plan: ABC, at: 2 }, 1), { plan: ['X', 'A', 'B', 'C'] }, 2)
  expect(r.at).toBe(3)
  expect(shape(r)).toEqual([['A', 'done'], ['B', 'open']])
})
test('a move backward appends, and past the end closes with no open row', () => {
  const back = send(send(base, { plan: ABC, at: 2 }, 1), { at: 1 }, 2)
  expect(shape(back).at(-1)).toEqual(['A', 'open'])
  const done = send(back, { at: 4 }, 3)
  expect(openRow(done)).toBeUndefined()
  expect([position(done), nowText(done)]).toEqual(['plan done', 'plan done'])
})
test('without a plan a row starts when step text changes, and clearing a plan waits for a new step', () => {
  const two = send(send(send(base, { step: 'spec' }, 1), { step: 'spec' }, 2), { step: 'build' }, 3)
  expect(shape(two)).toEqual([['spec', 'done'], ['build', 'open']])
  const cleared = send(send(two, { plan: ABC }, 4), { plan: [] }, 5)
  expect(openRow(cleared)).toBeUndefined()
  expect([cleared.plan, cleared.at, nowText(cleared)]).toEqual([undefined, undefined, 'build'])
})
test('prompt rows: floor, slash commands, quoting, and the fresh row dropped by the first status', () => {
  expect(addPromptRow(base, 'whats next', 1).log).toBeUndefined()
  expect(addPromptRow(base, '/compass more and some more words', 1).log).toBeUndefined()
  const one = addPromptRow(base, 'fix the keepwarm timer drift please', 1)
  expect(one.log?.[0]?.title).toBe('"fix the keepwarm timer drift please"')
  expect(shape(send(one, { step: 'build' }, 2))).toEqual([['build', 'open']])
  expect(shape(send(endTurn(one), { step: 'build' }, 2))).toEqual([['"fix the keepwarm timer drift please"', 'done'], ['build', 'open']])
})
test('a record with statusAt and no log logs no prompts and shows Now from step', () => {
  const old = { ...base, step: 'review', statusAt: 5 }
  expect(addPromptRow(old, 'a long enough typed prompt here', 9)).toEqual(old)
  expect(nowText(old)).toBe('review')
})
test('the log keeps 30 rows', () => {
  let r = base
  for (let i = 1; i <= 40; i++) r = send(r, { step: `s${i}` }, i)
  expect([r.log?.length, r.log?.[0]?.title]).toEqual([30, 's11'])
})
test('artifacts are filed under the row running at their time', () => {
  const r = send(send(base, { step: 'a' }, 10), { step: 'b' }, 20)
  const withArt = addArtifact(addArtifact(r, { kind: 'commit', sha: 'x', subject: 's', branch: 'b', at: 15 }),
    { kind: 'pr', url: 'u', number: 61, at: 25 })
  expect([rowCounts(withArt, 0), rowCounts(withArt, 1)]).toEqual(['1 commit', 'PR #61'])
})
test('status is behind after 3 commits or a PR, and a new status clears it', () => {
  const commit = (r: SessionRecord, n: number) => addArtifact(r, { kind: 'commit', sha: `c${n}`, subject: 's', branch: 'b', at: 10 + n })
  const s = send(base, { step: 'a' }, 10)
  expect(statusBehind(commit(commit(s, 1), 2))).toBeUndefined()
  const three = commit(commit(commit(s, 1), 2), 3)
  expect(statusBehind(three)).toBe('status behind: 3 commits')
  expect(statusBehind(addArtifact(s, { kind: 'pr', url: 'u', number: 1, at: 11 }))).toBe('status behind: PR')
  expect(statusBehind(send(three, { step: 'b' }, 100))).toBeUndefined()
})
test('the reply carries position and next', () => {
  expect(statusReply(send(base, { plan: ABC, at: 2 }, 1))).toBe('ok · 2/3 · next: C')
  expect(statusReply(send(base, { goal: 'g' }, 1))).toBe('ok')
})
test('limits and bad at values are refused by name', () => {
  const err = (input: StatusInput) => (applyStatus(base, input, 1) as { error?: string }).error
  expect(err({ plan: ['1', '2', '3', '4', '5', '6', '7', '8'] })).toContain('at most 7')
  expect(err({ plan: ['A', 'A'] })).toContain('must differ')
  expect(err({ waiting: ['1', '2', '3', '4'] })).toContain('at most 3')
  expect(err({ at: 1 })).toContain('needs a plan')
  for (const at of [0, 5, 1.5, NaN]) expect(err({ plan: ABC, at })).toContain('from 1 to 4')
})
test('plan and waiting text is flattened, stripped and cut; blanks drop; [] clears', () => {
  const r = send(base, { plan: ['a\n' + String.fromCharCode(27) + 'b', '  ', 'x'.repeat(80)], waiting: ['w'.repeat(90)] }, 1)
  expect(r.plan?.[0]).toBe('a b')
  expect([r.plan?.length, r.plan?.[1]?.length, r.waiting?.[0]?.length]).toEqual([2, 48, 60])
  expect(send(r, { waiting: [] }, 2).waiting).toBeUndefined()
})
```

In `tests/record.test.ts` add `mergeStored keeps plan, at, waiting and both logs, with one open row`: stored has `plan: ['A','B'], at: 2, waiting: ['w']` and an open row `B` at 5; current has no plan and an open prompt row at 9. Assert the merged record has the stored `plan`, `at` and `waiting`, two rows ordered by `startedAt`, and the first has `endedAt === 9`.

- [ ] **Step 2:** Run `claude plugin test plugins/session-compass`. Expected: the new tests FAIL (missing `hooks/timeline`).
- [ ] **Step 3:** Implement the interfaces above; extend `mergeStored` per the spec's "Persistence" section.
- [ ] **Step 4:** Run the three gates. Expected: all pass.
- [ ] **Step 5: Commit** `feat: session-compass plan fields and history log`.

### Task 2: Wire the tool, prompts and turns

**Files:**
- Modify: `hooks/register.tsx` (tool schema and description, reminder, `onlyStrings` becomes `parseStatus`, `prompt.submit`, `turn.complete`, tool reply)
- Test: `tests/timeline-wiring.test.ts` (new), `tests/status.test.ts`

**Interfaces:** consumes Task 1. `parseStatus(input: Record<string, unknown>): StatusInput` takes strings for `goal|step|next`, string arrays for `plan|waiting`, and a number for `at`; any other type counts as left out.

The tool description adds, in substance: `plan` is the 3 to 7 major steps of the whole job in the user's words (not your task list), sent once agreed and again only when it changes; `at` is the step in progress (length + 1 when all done); `waiting` lists what the user must do, `[]` once answered; send the call with your other tool calls, not as a turn of its own. The reminder text names `plan`, `at` and `waiting`. Prompt rows use the same "typed by the person, new turn, not dropped" test as `firstPrompt`. `turn.complete` (main loop only) applies `endTurn`.

- [ ] **Step 1: Write the failing tests** (use `startWorld`, `START`, `STATUS` as in `tests/status.test.ts`):
  - `a plan call stores rows and replies with the position`: call with `plan: ['A','B','C'], at: 2`; the result is `'ok · 2/3 · next: C'` and `world.data.get('session:sess-1')` matches `{ plan: ['A','B','C'], at: 2 }`.
  - `a refused plan leaves the record unchanged`: 8 steps; `deny` contains `at most 7` and `plan` is undefined.
  - `wrong types are ignored, not thrown`: `{ plan: 'A,B', at: '2', step: 'x' }` stores `step: 'x'` and no plan; `{ plan: 'A,B' }` alone returns a `deny` naming the fields.
  - `a typed prompt makes a row only until the first status`: submit a 30-character prompt, complete the turn, send a status, submit another long prompt; exactly one `prompt` row.
  - `a 0.3.1 record loads and logs no prompts`: seed `session:sess-1` with `step` and `statusAt`, no `log`; submit a long prompt; no `prompt` row.
  - In `tests/status.test.ts`, assert the tool schema keys are `goal, step, next, plan, at, waiting` and the reminder text contains `waiting`.
- [ ] **Step 2:** Run the tests. Expected: new tests FAIL.
- [ ] **Step 3:** Implement. The reply is `statusReply(written)`.
- [ ] **Step 4:** Run the three gates. Expected: pass.
- [ ] **Step 5: Commit** `feat: session-compass records plan, waiting and prompt rows`.

### Task 3: Band

**Files:**
- Modify: `hooks/band.tsx`
- Test: `tests/band.test.ts`, `tests/band-controls.test.tsx`

**Interfaces:** `formatBand` and `fullLines` keep their signatures. `BandLine` gains `isSplit?: true`; `bandView` then uses the short hint `▸ more`.

Segment order: where · Goal · position · status-behind · `! <first waiting> (+N)` (the `(+N)` only when more than one) · `Now: nowText` · `Next: nextText` · artifacts · tests. Ladder: today's one-line attempts; two lines whole; then, if position, waiting or `nextText` exists, the split layout from the spec (floor 12 cells; shorten Now, then Waiting, then Next; reserve the short hint); else today's cut. `isCut` is true whenever anything was shortened. `fullLines` order: where, Goal, status-behind, up to 5 newest closed rows as `✓ <title>`, `Now:`, `Next:`, every waiting item as `! <item>`.

- [ ] **Step 1: Write the failing tests:**

```ts
const planned = { ...rec, plan: ['Spec', 'Build the log', 'Sidebar pane'], at: 2, waiting: ['Approve design', 'Merge'] }
test('a wide band shows position, waiting, now and next', () => {
  expect(formatBand(planned, undefined, 250).text).toBe(
    'cubby · wt/feature-scan (feature/scan) · Goal: barcode fallback · 2/3 · ! Approve design (+1) · Now: Build the log · Next: Sidebar pane · 4 artifacts')
})
const maxed = {
  ...rec, repo: 'claude-skills', worktree: '/w/projects/claude-skills', branch: 'feat/compass-timeline',
  goal: 'g'.repeat(80), plan: ['a'.repeat(48), 'b'.repeat(48), 'c'.repeat(48)], at: 2,
  waiting: ['w'.repeat(60), 'x', 'y'], statusAt: 0,
  artifacts: [1, 2, 3].map(i => ({ kind: 'commit' as const, sha: `s${i}`, subject: 's', branch: 'b', at: i })),
}
test('at 100 columns and up, maximum fields keep position, behind, waiting and next visible', () => {
  for (const columns of [100, 120, 140]) {
    const line = formatBand(maxed, { passed: 1, failed: 9, warnings: 2 }, columns)
    const second = line.second ?? ''
    for (const want of ['2/3', 'status behind', '! www', 'Next: ccc']) expect(second).toContain(want)
    expect(cellWidth(line.text)).toBeLessThanOrEqual(columns)
    expect(cellWidth(second) + cellWidth(' ▸ more')).toBeLessThanOrEqual(columns)
  }
})
test('below 100 columns neither line overflows', () => {
  for (const columns of [99, 80, 50, 30]) {
    const line = formatBand(maxed, undefined, columns)
    expect(cellWidth(line.text)).toBeLessThanOrEqual(columns)
    expect(cellWidth(line.second ?? '')).toBeLessThanOrEqual(columns)
  }
})
test('fullLines lists done titles, now, next and every waiting item', () => {
  const log = [{ title: 'Spec', source: 'plan' as const, startedAt: 1, endedAt: 2 }]
  expect(fullLines({ ...planned, log }).slice(2)).toEqual(
    ['✓ Spec', 'Now: Build the log', 'Next: Sidebar pane', '! Approve design', '! Merge'])
})
```

In `tests/band-controls.test.tsx` add: a split band renders the button label `▸ more` at 120 columns.

- [ ] **Step 2:** Run the tests. Expected: new tests FAIL.
- [ ] **Step 3:** Implement; reuse `wrapTwo`, `fitCells`, `cellWidth`.
- [ ] **Step 4:** Run the three gates. Expected: pass.
- [ ] **Step 5: Commit** `feat: session-compass band shows position, waiting and next`.

### Task 4: Pane timeline

**Files:**
- Modify: `hooks/pane.tsx`, `hooks/register.tsx` (atom `earlier`, reset at `session.start`; `$.ui.open({ id: PANE_ID, title: 'Compass', columns: 50 })`)
- Test: `tests/pane.test.tsx`, `tests/band-controls.test.tsx`, `tests/fixtures/world.ts`

**Interfaces:** `PaneData` gains `isEarlierOpen: boolean`; `PaneActions` gains `onToggleEarlier: () => void`. The fold button key is `earlier`.

Order in "This session": where line, `Goal: …`, position as `Step 2 of 3` (or `Plan done`), status age (as today), status-behind, test lines (as today), `DONE` (or `DONE (from your prompts)` when every closed row is a prompt row and `statusAt` is unset), `NOW` (open row title or `nowText`, then duration, `step` detail when a plan is set, row counts), `NEXT`, `WAITING ON YOU`, `ARTIFACTS` (today's grouped list). Rules for NEXT, folding, dimming and narrow widths: the spec's "Pane" and "Staleness" sections. The right column (counts, duration) shares the title's line only when both fit `columns`; else it is dropped and the title wraps.

- [ ] **Step 1: Write the failing tests:**
  - `the timeline shows done, now, next and waiting`: after `plan: ['Spec','Build','Review'], at: 2, step: 'task 4', waiting: ['Approve']`, `ui.find` finds `DONE`, `/✓ Spec/`, `NOW`, `/▸ Build/`, `/task 4/`, `/○ Review/`, `WAITING ON YOU`, `/! Approve/`, `Step 2 of 3`.
  - `more than 8 done rows fold behind a button that unfolds them`: send steps `s1` to `s12`; `/▸ 3 earlier/` is found and `/✓ s1$/` is not; `ui.press({ key: 'earlier' })`; `/✓ s1$/` is found.
  - `no plan shows the next string; nothing reported says so`: with `next: 'open PR'` finds `/○ open PR/`; on a fresh record finds `not reported`.
  - `plan done shows Plan done and keeps a next note`: `plan: ['A'], at: 2, next: 'merge'` finds `Plan done` and `/merge/`.
  - `a session with only prompts is labelled from your prompts`: two long prompts, turns completed, finds `DONE (from your prompts)`.
  - `/compass asks for 50 columns`: record the `ui.open` event's `columns` in the world fixture (add `openedColumns: number[]`); assert `[50]`.
  - Update the existing test `the pane shows goal, step and next in full even at a narrow width` to the new sections, keeping its in-full assertion.
- [ ] **Step 2:** Run the tests. Expected: new tests FAIL.
- [ ] **Step 3:** Implement. Keep `pane.tsx` under 250 lines; move the timeline sections to `hooks/timeline-view.tsx` if it would pass that.
- [ ] **Step 4:** Run the three gates. Expected: pass.
- [ ] **Step 5: Commit** `feat: session-compass pane timeline`.

### Task 5: Docs and version

**Files:**
- Modify: `.claude-plugin/plugin.json` (version `0.4.0`, description names the timeline), `README.md`, the root `.claude-plugin/marketplace.json` entry, and the `session-compass` text in `docs/features/mods.html`, `site/index.html`, root `README.md`, `docs/catalog.html`, `docs/skills-catalog.md`, `docs/architecture.md` and `.html`, only where a sentence describing the mod is now wrong or incomplete.

- [ ] **Step 1:** Write the README sections: the new fields, the timeline pane, the band layout, status-behind, limits, and under "Data": up to 30 prompt excerpts of 48 characters can be stored for a session that never reports a status; do not paste secrets into prompts.
- [ ] **Step 2:** Update the other files. Keep the per-line copy-button contract in `CLAUDE.md`.
- [ ] **Step 3:** Run the three gates, `python3 scripts/validate_manifests.py`, `python3 scripts/sweep_counts.py --check` and `pytest tests/pytest`. Expected: pass.
- [ ] **Step 4: Commit** `docs: session-compass 0.4.0 timeline`.

## After the tasks (orchestrator)

1. One fresh-context review of `git diff origin/main...HEAD`; fix CRITICAL and HIGH.
2. Push `feat/compass-timeline`, open the PR, generate the manual-test checklist (`branch-test-checklist`).
3. Manual, by the owner: Compass tab beside Files; band wide and narrow; `claude --resume` shows the stored timeline.
