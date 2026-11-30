import type { EngineInterface, RenderElement } from 'claude-code'
import type { SessionRecord } from '../types'
import { cellWidth, sliceCells } from './cells'
import { basename } from './record'
import { nextText, nowText, position, statusBehind } from './timeline'

// main's tests import cellWidth from here; the one implementation is cells.ts (the branch's, which also keeps emoji whole).
export { cellWidth }

// Pure view builders: no `$` here (the host does not follow it out of register.tsx).
export type Tally = { passed: number; failed: number; warnings?: number }
// `text` is line one. `second` is line two, present only when line one could not hold it all.
// `isCut` is set when line two ends in an ellipsis, so the full text is worth opening.
// `isSplit`: line two holds the key facts, so the hint takes its short form to leave them room.
export type BandLine = { text: string; isDim: boolean; second?: string; isCut?: boolean; isSplit?: true }
type Els = Pick<ReturnType<EngineInterface['ui']['resolve']>, 'Box' | 'Text' | 'Button'>
export type BandControls = {
  isOpen: boolean
  full: readonly string[]
  hint: string
  onToggle: () => void
}

const SEPARATOR = '·'
const HINT_LONG = '▸ /compass more'
const HINT_SHORT = '▸ more'
const HINT_LONG_COLUMNS = 50
const HINT_SHORT_COLUMNS = 24

const DEFAULT_COLUMNS = 80
// On the split band, Now, Waiting and Next are never shortened below this.
const SPLIT_FLOOR = 12
const DONE_ROWS_IN_FULL = 5
// A word this wide with no space in it (a URL, a path) is broken to fill the line instead of moving whole.
const LONG_TOKEN_CELLS = 20

// A usable width: the host's number when it is a positive finite one, else a default.
export function safeColumns(columns: number): number {
  return Number.isFinite(columns) && columns >= 1 ? Math.floor(columns) : DEFAULT_COLUMNS
}

// The label of the button that opens the full text; empty where it would not fit.
export function hintLabel(columns: number): string {
  const width = safeColumns(columns)
  if (width >= HINT_LONG_COLUMNS) return HINT_LONG
  return width >= HINT_SHORT_COLUMNS ? HINT_SHORT : ''
}

// Cells the hint takes at the end of line two: its label and one gap.
export function hintReserve(columns: number): number {
  const label = hintLabel(columns)
  return label === '' ? 0 : cellWidth(label) + 1
}

// Fills one line from the front of `words`, counting terminal cells. A word wider than the whole
// line, or a long unbroken one that does not fit the room left, is cut between clusters to fill the line.
function takeLine(words: readonly string[], width: number): { line: string; rest: string[] } {
  let line = ''
  for (const [i, word] of words.entries()) {
    const joined = line === '' ? word : `${line} ${word}`
    if (cellWidth(joined) <= width) {
      line = joined
      continue
    }
    const room = width - (line === '' ? 0 : cellWidth(line) + 1)
    const isLong = cellWidth(word) > width || cellWidth(word) >= LONG_TOKEN_CELLS
    const { head, tail } = isLong ? sliceCells(word, room) : { head: '', tail: word }
    if (head === '') return { line, rest: words.slice(i) }
    return { line: line === '' ? head : `${line} ${head}`, rest: [tail, ...words.slice(i + 1)].filter(w => w !== '') }
  }
  return { line, rest: [] }
}

// Wraps `text` onto at most two lines of `columns` cells, breaking at a space (a separator's dot
// is dropped where the break replaces it). Only line two is cut: at its end, with an ellipsis,
// leaving `reserve` cells free for the hint.
export function wrapTwo(text: string, columns: number, reserve = 0): { first: string; second?: string; isCut: boolean } {
  const width = safeColumns(columns)
  const words = text.split(' ').filter(w => w !== '')
  if (words.length === 0) return { first: '', isCut: false }
  const taken = takeLine(words, width)
  const first = taken.line.replace(/ ·$/, '')
  const rest = taken.rest[0] === SEPARATOR ? taken.rest.slice(1) : taken.rest
  if (rest.length === 0) return { first, isCut: false }
  const tail = rest.join(' ')
  if (cellWidth(tail) <= width) return { first, second: tail, isCut: false }
  const room = Math.max(1, width - reserve)
  return { first, second: `${sliceCells(tail, room - 1).head.replace(/[\s·]+$/, '')}…`, isCut: true }
}

export const goalKey = (rec: { goal?: string } | null): string => rec?.goal ?? ''

function goalText(rec: SessionRecord): string {
  return rec.goal !== undefined ? `Goal: ${rec.goal}` : `Goal: "${rec.firstPrompt ?? '…'}" (no goal set)`
}

// Every field in full, one row each: what the expanded band shows. Nothing is shortened here.
export function fullLines(rec: SessionRecord): string[] {
  const behind = statusBehind(rec)
  const done = (rec.log ?? []).filter(row => row.endedAt !== undefined).slice(-DONE_ROWS_IN_FULL)
  const now = nowText(rec)
  const next = nextText(rec)
  return [
    `${rec.repo} · ${rec.worktree} (${rec.branch})`,
    goalText(rec),
    ...(behind !== undefined ? [behind] : []),
    ...done.map(row => `✓ ${row.title}`),
    ...(now !== undefined ? [`Now: ${now}`] : []),
    ...(next !== undefined ? [`Next: ${next}`] : []),
    ...(rec.waiting ?? []).map(item => `! ${item}`),
  ]
}

// A piece of the key facts: `body` may be shortened, `label` and `tail` never are.
type Fact = { label: string; body: string; tail: string }
const factText = (f: Fact): string => `${f.label}${f.body}${f.tail}`

// The facts the band must keep visible, in drawing order: where the plan stands, what the user
// must do, what is happening and what comes next.
function facts(rec: SessionRecord) {
  const at = position(rec)
  const now = nowText(rec)
  const next = nextText(rec)
  const [first, ...others] = rec.waiting ?? []
  const fact = (label: string, body: string, tail = ''): Fact => ({ label, body, tail })
  return {
    fixed: [at, statusBehind(rec)].filter((s): s is string => s !== undefined),
    waiting: first === undefined ? undefined : fact('! ', first, others.length > 0 ? ` (+${others.length})` : ''),
    // A finished plan is already said by the position.
    now: now === undefined || at === 'plan done' ? undefined : fact('Now: ', now),
    next: next === undefined ? undefined : fact('Next: ', next),
    isWorthSplitting: at !== undefined || first !== undefined || next !== undefined,
  }
}

const present = (items: readonly (string | undefined)[]): string[] => items.filter((s): s is string => s !== undefined)

// Two lines by role: where and goal on line one, the key facts on line two.
function splitBand(rec: SessionRecord, head: string, columns: number, isDim: boolean): BandLine {
  const { fixed, waiting, now, next } = facts(rec)
  const first = fitCells(head, columns)
  const reserve = columns >= HINT_SHORT_COLUMNS ? cellWidth(HINT_SHORT) + 1 : 0
  const parts = { waiting, now, next }
  const join = (): string => [...fixed, ...present([parts.waiting, parts.now, parts.next].map(f => f && factText(f)))].join(' · ')
  const whole = join()
  const isWhole = first === head && cellWidth(whole) <= columns
  if (isWhole) return { text: first, second: whole, isDim, isSplit: true }
  const room = Math.max(1, columns - reserve)
  for (const key of ['now', 'waiting', 'next'] as const) {
    const fact = parts[key]
    const over = cellWidth(join()) - room
    if (fact === undefined || over <= 0) continue
    parts[key] = { ...fact, body: fitCells(fact.body, Math.max(SPLIT_FLOOR, cellWidth(fact.body) - over)) }
  }
  return { text: first, second: fitCells(join(), room), isDim, isCut: true, isSplit: true }
}

export function tally(runs: readonly unknown[] | undefined): Tally | undefined {
  if (runs === undefined) return undefined
  let passed = 0
  let failed = 0
  let isAny = false
  let warnings = 0
  for (const run of runs) {
    // A run restored from history (test-board marks it stale) is not this session's: it neither counts nor warns.
    if (run !== null && typeof run === 'object' && (run as Record<string, unknown>).stale === true) continue
    isAny = true
    if (run === null || typeof run !== 'object') { warnings += 1; continue }
    const r = run as Record<string, unknown>
    const countValues = [r.total, r.passed, r.failed, r.skipped]
    const valid = r.parsed === true && countValues.every(n => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0)
      && r.total === (r.passed as number) + (r.failed as number) + (r.skipped as number)
      && Number.isSafeInteger(passed + (r.passed as number)) && Number.isSafeInteger(failed + (r.failed as number))
      && r.countsIssue === undefined
    if (valid) {
      passed += r.passed as number
      failed += r.failed as number
    }
    // A warning is evidence of trouble. An unknown status is the normal live shape; failed tests show as ✗; restored history is not trouble.
    if (!valid || r.commandStatus === 'tool-error' || r.commandStatus === 'interrupted' || r.outputIncomplete === true
      || (Number.isSafeInteger(r.exitCode) && r.exitCode !== 0)) warnings += 1
  }
  return isAny ? { passed, failed, warnings } : undefined
}

const lastTwo = (path: string): string => path.split('/').filter(Boolean).slice(-2).join('/')

export function formatBand(rec: SessionRecord, tests: Tally | undefined, bodyColumns: number): BandLine {
  const columns = safeColumns(bodyColumns)
  const isDim = rec.goal === undefined
  const goal = goalText(rec)
  const key = facts(rec)
  const count = rec.artifacts.length
  const artifacts = `${count} artifact${count === 1 ? '' : 's'}`
  const testText = tests ? `tests ${tests.passed} ✓ ${tests.failed} ✗` : undefined
  const isFailing = (tests?.failed ?? 0) > 0
  const warnings = tests?.warnings ?? 0
  // Reserve failed tests and warnings first: dropping optional segments must not erase a failed/unknown run.
  const warning = warnings > 0 ? `tests: ${warnings} warning${warnings === 1 ? '' : 's'}` : undefined
  const reserved = [isFailing ? testText : undefined, warning].filter((s): s is string => s !== undefined).join(' · ')
  const prefix = reserved === '' ? '' : `${reserved} · `
  // The reserved part alone fills the line: the goal is dropped, so the full text is still worth opening.
  if (cellWidth(prefix) >= columns) return { text: fitCells(reserved, columns), isDim, second: '', isCut: true }
  const where = (wt: string): string => (rec.branch === '' ? `${rec.repo} · ${wt}` : `${rec.repo} · ${wt} (${rec.branch})`)
  const attempts = [
    { wt: lastTwo(rec.worktree), hasArtifacts: true, hasTests: true },
    { wt: lastTwo(rec.worktree), hasArtifacts: false, hasTests: true },
    { wt: lastTwo(rec.worktree), hasArtifacts: false, hasTests: false },
    { wt: basename(rec.worktree), hasArtifacts: false, hasTests: false },
  ]
  const texts = attempts.map(a => prefix + [
    where(a.wt),
    goal,
    ...key.fixed,
    ...[key.waiting, key.now, key.next].map(f => f && factText(f)),
    a.hasArtifacts ? artifacts : undefined,
    a.hasTests && !isFailing ? testText : undefined,
  ].filter((s): s is string => s !== undefined).join(' · '))
  // One line while any form fits: optional segments drop first, as before.
  const oneLine = texts.find(t => cellWidth(t) <= columns)
  if (oneLine !== undefined) return { text: oneLine, isDim }
  // Otherwise two lines: the fullest form that fits them whole, else the shortest, cut at the end of line two.
  for (const t of texts) {
    const wrapped = wrapTwo(t, columns)
    if (!wrapped.isCut) return { text: wrapped.first, isDim, ...(wrapped.second === undefined ? {} : { second: wrapped.second }) }
  }
  if (key.isWorthSplitting) return splitBand(rec, `${prefix}${where(basename(rec.worktree))} · ${goal}`, columns, isDim)
  const cut = wrapTwo(texts[texts.length - 1] ?? '', columns, hintReserve(columns))
  return { text: cut.first, isDim, second: cut.second ?? '', isCut: true }
}

// Cuts to at most `max` terminal cells, ending in `…` when anything was cut.
function fitCells(text: string, max: number): string {
  const flat = text.replace(/\s+/g, ' ').trim()
  if (cellWidth(flat) <= max) return flat
  if (max <= 0) return ''
  return `${sliceCells(flat, max - 1).head}…`
}

// The compass band stacked above whatever the next band drew: two rows at most, or the full text.
export function bandView({ Box, Text, Button }: Els, line: BandLine, below: RenderElement, ctl: BandControls): RenderElement {
  const hint = line.isSplit === true && ctl.hint !== '' ? HINT_SHORT : ctl.hint
  if (ctl.isOpen) {
    return (
      <Box flexDirection="column">
        {ctl.full.map((row, i) => (
          <Box key={`row-${i}`} flexDirection="column">
            <Text dimColor={line.isDim && row.startsWith('Goal: ')} wrap="wrap">{row}</Text>
          </Box>
        ))}
        <Button key="more" plain dimColor label="▾ fold" onPress={ctl.onToggle} />
        {below}
      </Box>
    )
  }
  return (
    <Box flexDirection="column">
      <Text dimColor={line.isDim} wrap="truncate-end">{line.text}</Text>
      {line.second !== undefined && line.isCut !== true && <Text dimColor={line.isDim} wrap="truncate-end">{line.second}</Text>}
      {line.isCut === true && (line.second !== '' || hint !== '') && (
        <Box flexDirection="row">
          <Text dimColor={line.isDim} wrap="truncate-end">{line.second ?? ''}</Text>
          {hint !== '' && <Text> </Text>}
          {hint !== '' && <Button key="more" plain dimColor label={hint} onPress={ctl.onToggle} />}
        </Box>
      )}
      {below}
    </Box>
  )
}
