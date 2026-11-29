import { expect, test } from 'claude-code/testing'
import type { Row, SessionRecord } from '../types'
import { START, T0, WT, startWorld, type World } from './fixtures/world'

const STATUS = 'mcp__session-compass__compass_status'
const LONG = 'fix the keepwarm timer drift please'
const stored = (world: World) => world.data.get('session:sess-1') as SessionRecord
const promptRows = (world: World): Row[] => (stored(world).log ?? []).filter(r => r.source === 'prompt')

test('a plan call stores rows and replies with the position', async ($, on) => {
  const { world } = startWorld(on)
  await $.session.start(START)
  const out = await $.tool.call({ tool: STATUS, plan: ['A', 'B', 'C'], at: 2 } as never)
  expect(out.result).toBe('ok · 2/3 · next: C')
  expect(stored(world)).toMatchObject({ plan: ['A', 'B', 'C'], at: 2 })
  expect(stored(world).log?.map(r => r.title)).toEqual(['A', 'B'])
})

test('waiting is stored and an empty list clears it', async ($, on) => {
  const { world } = startWorld(on)
  await $.session.start(START)
  await $.tool.call({ tool: STATUS, waiting: ['approve'] } as never)
  expect(stored(world).waiting).toEqual(['approve'])
  await $.tool.call({ tool: STATUS, waiting: [] } as never)
  expect(stored(world).waiting).toBeUndefined()
})

test('a refused plan leaves the record unchanged', async ($, on) => {
  const { world } = startWorld(on)
  await $.session.start(START)
  const out = await $.tool.call({ tool: STATUS, plan: ['1', '2', '3', '4', '5', '6', '7', '8'] } as never)
  expect(out.deny).toContain('at most 7')
  expect(stored(world).plan).toBeUndefined()
})

test('wrong types are ignored, not thrown', async ($, on) => {
  const { world } = startWorld(on)
  await $.session.start(START)
  await $.tool.call({ tool: STATUS, plan: 'A,B', at: '2', waiting: [1, 2], step: 'x' } as never)
  expect(stored(world).step).toBe('x')
  expect(stored(world).plan).toBeUndefined()
  expect(stored(world).waiting).toBeUndefined()
  const alone = await $.tool.call({ tool: STATUS, plan: 'A,B' } as never)
  expect(alone.deny).toContain('goal, step, next, plan, at, waiting')
})

test('a typed prompt makes a row only until the first status', async ($, on) => {
  const { world } = startWorld(on)
  await $.session.start(START)
  await $.prompt.submit({ text: LONG } as never)
  await $.turn.complete({ turnId: 't1', text: 'done' } as never)
  await $.tool.call({ tool: STATUS, step: 'build' } as never)
  await $.prompt.submit({ text: 'another long typed prompt right here' } as never)
  expect(promptRows(world).length).toBe(1)
})

test('a status in the same turn as the first prompt drops the prompt row', async ($, on) => {
  const { world } = startWorld(on)
  await $.session.start(START)
  await $.prompt.submit({ text: LONG } as never)
  await $.tool.call({ tool: STATUS, step: 'build' } as never)
  expect(promptRows(world).length).toBe(0)
})

test('a 0.3.1 record loads and logs no prompts', async ($, on) => {
  const old = {
    id: 'sess-1', repo: 'cubby', worktree: WT, branch: 'feature/scan', step: 'review', statusAt: 1,
    lastActive: 1, artifacts: [],
  }
  const { world } = startWorld(on, {}, { 'session:sess-1': old, index: ['sess-1'] })
  await $.session.start(START)
  await $.prompt.submit({ text: LONG } as never)
  expect(promptRows(world).length).toBe(0)
  expect(stored(world).step).toBe('review')
})

test('a prompt row stores the text that entered, after any masking hook', async ($, on) => {
  const { world } = startWorld(on, { masked: 'deploy with the token [masked] please' })
  await $.session.start(START)
  await $.prompt.submit({ text: 'deploy with the token abc123secret please' } as never)
  expect(promptRows(world).map(r => r.title)).toEqual(['"deploy with the token [masked] please"'])
})

test('hidden prompts and slash commands make no prompt row', async ($, on) => {
  const { world } = startWorld(on)
  await $.session.start(START)
  await $.prompt.submit({ text: 'a hidden prompt the person never typed', isMeta: true } as never)
  await $.prompt.submit({ text: 'run the long review command on this', command: { name: 'review' } } as never)
  expect(promptRows(world).length).toBe(0)
})

test('an artifact is timed from when its call began, so a status beside it is not behind', async ($, on) => {
  const { world, clock } = startWorld(on)
  on('tool.call', { tool: 'Write' }, async () => {
    await clock.advance(5_000)
    return { result: {}, text: 'ok' } as never
  })
  await $.session.start(START)
  await $.tool.call({ tool: 'Write', file_path: `${WT}/docs/a.md`, content: 'x' } as never)
  expect(stored(world).artifacts[0]?.at).toBe(T0)
})

test('the first prompt kept as the goal stand-in is what entered, never hidden or a command', async ($, on) => {
  const { world } = startWorld(on, { masked: 'use the key [masked] for this job' })
  await $.session.start(START)
  await $.prompt.submit({ text: 'a hidden prompt the person never typed', isMeta: true } as never)
  expect(stored(world).firstPrompt).toBeUndefined()
  await $.prompt.submit({ text: 'use the key abc123secret for this job' } as never)
  expect(stored(world).firstPrompt).toBe('use the key [masked] for this job')
})
