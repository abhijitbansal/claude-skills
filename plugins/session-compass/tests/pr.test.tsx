import type { On } from 'claude-code'
import { describe, expect, test, type Engine } from 'claude-code/testing'
import { formatBand, fullLines } from '../hooks/band'
import { cellWidth } from '../hooks/cells'
import { PR_ARGS, branchAtHead, parsePr, prLabel, repoOf } from '../hooks/pr'
import { newRecord } from '../hooks/record'
import { BAND_PROPS, PANE_PROPS, START, WT, startWorld } from './fixtures/world'

const URL = 'https://github.com/me/cubby/pull/42'
const check = (conclusion: string, over = {}) => ({ name: 'test', workflowName: 'ci', status: 'COMPLETED', conclusion, startedAt: '2026-12-01T00:00:00Z', ...over })
const row = (over = {}) => ({
  number: 42, url: URL, isDraft: false, isCrossRepository: false, mergeable: 'MERGEABLE', mergeStateStatus: 'CLEAN', reviewDecision: '',
  statusCheckRollup: [check('SUCCESS')], ...over,
})
const label = (over = {}): string | undefined => {
  const pr = parsePr(JSON.stringify([row(over)]))
  return pr ? prLabel(pr) : undefined
}

describe('parsePr', () => {
  test('names the state that decides what happens next', () => {
    expect(label()).toBe('PR #42 ready to merge')
    expect(label({ reviewDecision: 'APPROVED' })).toBe('PR #42 ready to merge')
    expect(label({ reviewDecision: 'REVIEW_REQUIRED' })).toBe('PR #42 needs review')
    expect(label({ isDraft: true })).toBe('PR #42 draft')
    expect(label({ statusCheckRollup: [check('SUCCESS'), check('FAILURE', { name: 'lint' })] })).toBe('PR #42 checks failing')
    expect(label({ statusCheckRollup: [check('', { status: 'IN_PROGRESS' })] })).toBe('PR #42 checks running')
    expect(label({ mergeable: 'CONFLICTING' })).toBe('PR #42 has conflicts')
    expect(label({ reviewDecision: 'CHANGES_REQUESTED' })).toBe('PR #42 changes requested')
  })
  test('no checks reported yet is only open, never ready', () => {
    expect(label({ statusCheckRollup: [] })).toBe('PR #42 open')
    expect(label({ statusCheckRollup: null })).toBe('PR #42 open')
  })
  test('ready needs GitHub to say it can merge', () => {
    expect(label({ mergeable: 'UNKNOWN', mergeStateStatus: 'UNKNOWN' })).toBe('PR #42 open')
    expect(label({ mergeStateStatus: 'BLOCKED' })).toBe('PR #42 blocked')
    expect(label({ mergeStateStatus: 'BEHIND' })).toBe('PR #42 blocked')
    expect(label({ mergeStateStatus: 'BLOCKED', reviewDecision: 'REVIEW_REQUIRED' })).toBe('PR #42 needs review')
  })
  test('commit statuses count like check runs', () => {
    expect(label({ statusCheckRollup: [{ context: 'ci/x', state: 'PENDING' }] })).toBe('PR #42 checks running')
    expect(label({ statusCheckRollup: [{ context: 'ci/x', state: 'ERROR' }] })).toBe('PR #42 checks failing')
    expect(label({ statusCheckRollup: [{ context: 'ci/x', state: 'SUCCESS' }] })).toBe('PR #42 ready to merge')
  })
  test('a rerun replaces the older run of the same check', () => {
    const rerun = check('SUCCESS', { startedAt: '2026-12-01T01:00:00Z' })
    expect(label({ statusCheckRollup: [rerun, check('CANCELLED')] })).toBe('PR #42 ready to merge')
  })
  test('none open is null; a fork PR is not this branch; junk is undefined', () => {
    expect(parsePr('[]')).toBeNull()
    expect(parsePr(JSON.stringify([row({ isCrossRepository: true })]))).toBeNull()
    for (const junk of ['', 'not json', '{}', '[{"number":"x"}]']) expect(parsePr(junk)).toBeUndefined()
  })
})

test('a detached HEAD is matched to the pushed branch it sits on', () => {
  expect(branchAtHead('HEAD\nmain\nfeat/slim\n')).toBe('feat/slim')
  expect(branchAtHead('HEAD\nmain\n')).toBeUndefined()
})

test('the repo asked is the one origin names, without any login in the URL', () => {
  for (const url of ['git@github.com:me/cubby.git', 'https://github.com/me/cubby', 'https://tok@github.com/me/cubby.git\n', 'ssh://git@github.com:22/me/cubby.git']) {
    expect(repoOf(url)).toBe('github.com/me/cubby')
  }
  for (const url of ['', '/srv/git/cubby.git', '../cubby', 'git@work:me/cubby.git', 'https://gitlab.com/a/b/c.git']) {
    expect(repoOf(url)).toBeUndefined()
  }
})

const rec = {
  ...newRecord('s1', { repo: 'cubby', worktree: '/w/cubby', branch: 'feature/scan' }, 0),
  goal: 'g'.repeat(80), plan: ['a'.repeat(48), 'b'.repeat(48), 'c'.repeat(48)], at: 2, waiting: ['w'.repeat(60), 'x'],
}
const PR = { number: 42, url: URL, state: 'needs review' } as const

test('the band names the PR beside its branch, and the key facts still fit from 100 columns', () => {
  expect(formatBand({ ...rec, goal: 'scan' }, 400, PR).text).toContain('(feature/scan) · PR #42 needs review · Goal: scan')
  for (const columns of [100, 120, 140]) {
    const line = formatBand(rec, columns, PR)
    expect(line.text).toContain('PR #42 needs review')
    for (const want of ['2/3', '! www', 'Next: ccc']) expect(line.second ?? '').toContain(want)
    expect(cellWidth(line.text)).toBeLessThanOrEqual(columns)
    expect(cellWidth(line.second ?? '')).toBeLessThanOrEqual(columns)
  }
  expect(fullLines(rec, PR)).toContain(`PR #42 needs review · ${URL}`)
})

const GH = PR_ARGS('github.com/me/cubby', 'feature/scan').join(' ')
const PUSHED = 'rev-parse --verify --quiet refs/remotes/origin/feature/scan'
const bottom = (on: On) => on('ui.render', { component: 'AbovePrompt' }, ($, e) => {
  const { Box } = $.ui.resolve(e)
  return <Box />
})
const band = ($: Engine) => $.ui.mount({
  plugin: 'session-compass', surface: 'terminal', component: 'AbovePrompt', props: { ...BAND_PROPS, bodyColumns: 300 } as never,
})
const turnDone = { turnId: 't1', text: 'ok' } as never

test('an open PR made in another session shows without any capture; pressing it in the pane copies its URL', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = JSON.stringify([row({ isDraft: true })])
  await $.session.start(START)
  await clock.settle()
  expect(await (await band($)).find({ text: /PR #42 draft/ })).toBeDefined()
  const pane = await $.ui.mount({ plugin: 'session-compass', surface: 'terminal', component: 'Pane', requestId: 'compass', props: PANE_PROPS } as never)
  await pane.press({ key: 'pr' })
  expect(world.copied).toEqual([URL])
})

test('a branch that was never pushed is not sent to GitHub', async ($, on) => {
  const { world, clock } = startWorld(on)
  await $.session.start(START)
  await clock.settle()
  expect(world.ran.filter(argv => argv[0] === 'gh')).toEqual([])
})

test('a merge elsewhere clears the PR after the next turn; a failed lookup keeps it', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = JSON.stringify([row()])
  await $.session.start(START)
  await clock.settle()
  delete world.git[GH]
  await clock.advance(61_000)
  await $.turn.complete(turnDone)
  await clock.settle()
  expect(await (await band($)).find({ text: /PR #42 ready to merge/ })).toBeDefined()
  world.git[GH] = '[]'
  await clock.advance(61_000)
  await $.turn.complete(turnDone)
  await clock.settle()
  expect(await (await band($)).find({ text: /PR #42/ })).toBeUndefined()
})

test('running checks are looked at again with nobody typing, and the looking stops', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = JSON.stringify([row({ statusCheckRollup: [check('', { status: 'QUEUED' })] })])
  await $.session.start(START)
  await clock.settle()
  expect(await (await band($)).find({ text: /checks running/ })).toBeDefined()
  world.git[GH] = JSON.stringify([row()])
  await clock.advance(61_000)
  expect(await (await band($)).find({ text: /ready to merge/ })).toBeDefined()
  const calls = () => world.ran.filter(argv => argv[0] === 'gh').length
  const settled = calls()
  await clock.advance(30 * 60_000)
  expect(calls()).toBe(settled)
})

test('moving to another branch drops the old PR at once', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  on('tool.call', { tool: 'Bash' }, () => ({ result: { stdout: '', stderr: '', interrupted: false }, text: '' }) as never)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = JSON.stringify([row()])
  await $.session.start(START)
  await clock.settle()
  world.git['rev-parse --abbrev-ref HEAD'] = 'main\n'
  await $.tool.call({ tool: 'Bash', command: 'git switch main' } as never)
  expect(await (await band($)).find({ text: /PR #42/ })).toBeUndefined()
})

test('a detached worktree finds its PR through the pushed branch at HEAD', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  world.git['rev-parse --abbrev-ref HEAD'] = 'HEAD\n'
  world.git['for-each-ref --points-at HEAD --format=%(refname:lstrip=3) refs/remotes/origin'] = 'HEAD\nfeature/scan\n'
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = JSON.stringify([row()])
  await $.session.start(START)
  await clock.settle()
  expect(world.seen.get('record')).toMatchObject({ worktree: WT, branch: 'HEAD' })
  expect(await (await band($)).find({ text: /PR #42 ready to merge/ })).toBeDefined()
})

test('a slow GitHub never holds up the start of a session', async ($, on) => {
  const { world, clock } = startWorld(on)
  world.git[PUSHED] = 'abc\n'
  world.isGhHanging = true
  await $.session.start(START)
  await clock.settle()
  expect(world.seen.get('record')).toMatchObject({ id: 'sess-1' })
})

const bash = (on: On) => on('tool.call', { tool: 'Bash' }, () => ({ result: { stdout: '', stderr: '', interrupted: false }, text: '' }) as never)
const running = () => JSON.stringify([row({ statusCheckRollup: [check('', { status: 'QUEUED' })] })])
const asked = (world: { ran: string[][] }) => world.ran.filter(argv => argv[0] === 'gh').length

test('an answer from before a push neither shows nor delays the look the push asked for', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  bash(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = running()
  let release = (_: unknown) => {}
  world.ghGate = new Promise(resolve => { release = resolve })
  await $.session.start(START)
  await clock.settle()
  world.git[GH] = '[]'
  await $.tool.call({ tool: 'Bash', command: 'gh pr merge 42' } as never)
  world.ghGate = undefined
  release(undefined)
  await clock.settle()
  expect(await (await band($)).find({ text: /PR #42/ })).toBeUndefined()
  await clock.advance(2_000)
  expect(asked(world)).toBe(2)
})

test('a detached worktree drops its PR once HEAD sits on no pushed branch', async ($, on) => {
  const { world, clock } = startWorld(on)
  const AT = 'for-each-ref --points-at HEAD --format=%(refname:lstrip=3) refs/remotes/origin'
  bottom(on)
  world.git['rev-parse --abbrev-ref HEAD'] = 'HEAD\n'
  world.git[AT] = 'feature/scan\n'
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = JSON.stringify([row()])
  await $.session.start(START)
  await clock.settle()
  world.git[AT] = ''
  await clock.advance(61_000)
  await $.turn.complete(turnDone)
  await clock.settle()
  expect(await (await band($)).find({ text: /PR #42/ })).toBeUndefined()
})

test('a git check that cannot run keeps the PR', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = JSON.stringify([row()])
  await $.session.start(START)
  await clock.settle()
  world.stuck.add(PUSHED)
  await clock.advance(61_000)
  await $.turn.complete(turnDone)
  await clock.settle()
  expect(await (await band($)).find({ text: /PR #42/ })).toBeDefined()
})

test('one failed look does not end the looking, and an hour does', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = running()
  await $.session.start(START)
  await clock.settle()
  delete world.git[GH]
  await clock.advance(61_000)
  world.git[GH] = running()
  await clock.advance(3 * 60 * 60_000)
  expect(asked(world)).toBe(61)
})

test('a turn that ends soon after a look still gets one, when the minute is up', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = JSON.stringify([row()])
  await $.session.start(START)
  await clock.settle()
  world.git[GH] = '[]'
  await clock.advance(20_000)
  await $.turn.complete(turnDone)
  await clock.advance(41_000)
  expect(await (await band($)).find({ text: /PR #42/ })).toBeUndefined()
})

test('git and gh are asked in the recorded worktree, wherever the session stands', async ($, on) => {
  const { world, clock } = startWorld(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = '[]'
  await $.session.start(START)
  await clock.settle()
  const at = (first: string) => world.cwds[world.ran.findIndex(argv => argv.join(' ').startsWith(first))]
  expect(at('gh')).toBe(WT)
  expect(at('git rev-parse --verify')).toBe(WT)
})

test('after a long run of checks, a PR GitHub has yet to judge is still looked at again', async ($, on) => {
  const { world, clock } = startWorld(on)
  bottom(on)
  world.git[PUSHED] = 'abc\n'
  world.git[GH] = running()
  await $.session.start(START)
  await clock.settle()
  await clock.advance(5 * 60_000)
  world.git[GH] = JSON.stringify([row({ mergeable: 'UNKNOWN' })])
  await clock.advance(60_000)
  expect(await (await band($)).find({ text: /PR #42 open/ })).toBeDefined()
  world.git[GH] = JSON.stringify([row()])
  await clock.advance(61_000)
  expect(await (await band($)).find({ text: /ready to merge/ })).toBeDefined()
})

test('a failed first look is tried twice more, then left alone', async ($, on) => {
  const { world, clock } = startWorld(on)
  world.git[PUSHED] = 'abc\n'
  await $.session.start(START)
  await clock.settle()
  await clock.advance(30 * 60_000)
  expect(asked(world)).toBe(3)
})
