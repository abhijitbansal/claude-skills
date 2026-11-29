import { expect, test } from 'claude-code/testing'
import type { SessionRecord } from '../types'
import { addArtifact, applyStatus, newRecord, type StatusInput } from '../hooks/record'
import { addPromptRow, endTurn, nowText, openRow, position, rowCounts, statusBehind, statusReply } from '../hooks/timeline'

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

test('a reworded plan re-sent without at keeps the position and duplicates nothing', () => {
  const five = ['Spec', 'Plan', 'Build', 'Review', 'PR']
  const words = ['Write spec', 'Write plan', 'Build it', 'Review it', 'Open PR']
  const r = send(send(base, { plan: five, at: 3 }, 1), { plan: words }, 2)
  expect(r.at).toBe(3)
  expect(shape(send(r, { at: 3 }, 3))).toEqual([['Spec', 'done'], ['Plan', 'done'], ['Build it', 'open']])
})
test('a new job with as many steps starts at step 1', () => {
  const first = send(base, { goal: 'one', plan: ABC, at: 3 }, 1)
  expect(send(first, { goal: 'two', plan: ['X', 'Y', 'Z'] }, 2).at).toBe(1)
})
test('stepping back and forward again logs no skipped step twice', () => {
  const r = send(send(send(send(base, { plan: ['A', 'B', 'C', 'D'] }, 1), { at: 3 }, 2), { at: 2 }, 3), { at: 4 }, 4)
  expect((r.log ?? []).map(x => x.title)).toEqual(['A', 'B', 'C', 'B', 'D'])
})
test('a goal-only or waiting-only first status removes the fresh prompt row', () => {
  const one = addPromptRow(base, 'fix the keepwarm timer drift please', 1)
  expect(send(one, { goal: 'g' }, 2).log).toBeUndefined()
  expect(send(one, { waiting: ['w'] }, 2).log).toBeUndefined()
})
test('a closed last row does not collect what was made after it ended', () => {
  const done = send(send(base, { plan: ['A'] }, 10), { at: 2 }, 20)
  const later = addArtifact(addArtifact(done, { kind: 'commit', sha: 'x', subject: 's', branch: 'b', at: 15 }),
    { kind: 'pr', url: 'u', number: 7, at: 500 })
  expect(rowCounts(later, 0)).toBe('1 commit')
})

test('a reworded plan with a different step count keeps the position and duplicates nothing', () => {
  const five = ['Spec', 'Plan', 'Build', 'Review', 'PR']
  const six = ['Write spec', 'Write plan', 'Build it', 'Test it', 'Review it', 'Open PR']
  const r = send(send(base, { plan: five, at: 3 }, 1), { plan: six }, 2)
  expect(r.at).toBe(3)
  expect(shape(send(r, { at: 4 }, 3))).toEqual([['Spec', 'done'], ['Plan', 'done'], ['Build it', 'done'], ['Test it', 'open']])
  expect(send(send(base, { plan: five, at: 5 }, 1), { plan: ['X', 'Y'] }, 2).at).toBe(2)
  expect(send(send(base, { plan: ABC, at: 4 }, 1), { plan: ['X', 'Y'] }, 2).at).toBe(1)
})
