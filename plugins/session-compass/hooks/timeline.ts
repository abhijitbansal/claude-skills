import type { Artifact, Row, SessionRecord } from '../types'
import { LIMITS, truncate } from './text'

// The row log and what band and pane read off a record. Pure, no `$`. Rows are oldest first;
// at most one has no `endedAt`: it is "Now". Closed rows are never rewritten.

const cap = (log: Row[]): Row[] => log.slice(-LIMITS.rows)

const closeRow = ({ isFresh: _, ...row }: Row, now: number): Row => ({ ...row, endedAt: row.endedAt ?? now })

const closeAll = (log: readonly Row[], now: number): Row[] =>
  log.map(row => (row.endedAt === undefined ? closeRow(row, now) : row))

const findOpen = (log: readonly Row[]): Row | undefined => log.find(row => row.endedAt === undefined)

export const openRow = (rec: SessionRecord): Row | undefined => findOpen(rec.log ?? [])

// The first status ends the prompt source. A prompt row opened in this same turn is the request
// that started the work, so it is removed instead of showing as done.
function leavePrompts(log: readonly Row[], now: number): Row[] {
  const open = findOpen(log)
  if (open?.source !== 'prompt') return [...log]
  return open.isFresh === true ? log.filter(row => row !== open) : closeAll(log, now)
}

// Items before the current one that happened without ever being "Now".
function skippedItems(prev: SessionRecord, plan: readonly string[], at: number, log: readonly Row[]): string[] {
  const isLogged = (title: string, since: number): boolean =>
    log.some(r => r.source === 'plan' && r.title === title && r.startedAt >= since)
  if (prev.plan === undefined) return plan.slice(0, at - 1).filter(title => !isLogged(title, 0))
  const prevAt = prev.at ?? 1
  const isUnchanged = prev.plan.length === plan.length && prev.plan.every((item, i) => item === plan[i])
  if (!isUnchanged || at <= prevAt) return []
  // Only rows from this plan count as already logged: an earlier job may reuse a title.
  const wasOpen = findOpen(log)?.title
  return plan.slice(prevAt - 1, at - 1).filter(title => title !== wasOpen && !isLogged(title, prev.planSince ?? 0))
}

function planLog(prev: SessionRecord, plan: readonly string[], at: number, log: Row[], now: number): Row[] {
  const current = plan[at - 1]
  const open = findOpen(log)
  if (open?.source === 'plan' && current !== undefined) {
    if (open.title === current) return log
    // Same position and the old title is gone: a rewording, so the open row keeps its start.
    if (prev.plan !== undefined && at === prev.at && !plan.includes(open.title)) {
      return log.map(row => (row === open ? { ...row, title: current } : row))
    }
  }
  const skipped: Row[] = skippedItems(prev, plan, at, log)
    .map(title => ({ title, source: 'plan', startedAt: now, endedAt: now }))
  const started: Row[] = current === undefined ? [] : [{ title: current, source: 'plan', startedAt: now }]
  return [...closeAll(log, now), ...skipped, ...started]
}

function stepLog(prev: SessionRecord, next: SessionRecord, log: Row[], now: number): Row[] {
  // A cleared plan closes its row; only a new step opens the next one.
  const base = prev.plan !== undefined ? closeAll(log, now) : log
  if (next.step === prev.step) return base
  const closed = closeAll(base, now)
  return next.step === undefined ? closed : [...closed, { title: next.step, source: 'status', startedAt: now }]
}

export function advanceLog(prev: SessionRecord, next: SessionRecord, now: number): Row[] {
  const log = prev.statusAt === undefined ? leavePrompts(prev.log ?? [], now) : [...(prev.log ?? [])]
  return cap(next.plan === undefined
    ? stepLog(prev, next, log, now)
    : planLog(prev, next.plan, next.at ?? 1, log, now))
}

// Typed prompts make rows only while no status was ever sent.
export function addPromptRow(rec: SessionRecord, text: string, now: number): SessionRecord {
  const typed = text.trim()
  if (rec.statusAt !== undefined || typed.length < LIMITS.promptMin || typed.startsWith('/')) return rec
  const row: Row = { title: `"${truncate(typed, LIMITS.promptTitle)}"`, source: 'prompt', startedAt: now, isFresh: true }
  return { ...rec, log: cap([...closeAll(rec.log ?? [], now), row]) }
}

export function endTurn(rec: SessionRecord): SessionRecord {
  if (rec.log?.some(row => row.isFresh === true) !== true) return rec
  return { ...rec, log: rec.log.map(({ isFresh: _, ...row }) => row) }
}

// Joins two logs by start time; only the newest open row stays open.
export function mergeLogs(a: readonly Row[], b: readonly Row[]): Row[] {
  const sorted = [...a, ...b].sort((x, y) => x.startedAt - y.startedAt)
  const newestOpen = sorted.map(r => r.endedAt === undefined).lastIndexOf(true)
  return cap(sorted.map((row, i) =>
    row.endedAt !== undefined || i === newestOpen ? row : closeRow(row, sorted[i + 1]?.startedAt ?? row.startedAt)))
}

const isPlanDone = (rec: SessionRecord): boolean => rec.plan !== undefined && (rec.at ?? 1) > rec.plan.length

export function position(rec: SessionRecord): string | undefined {
  if (rec.plan === undefined) return undefined
  return isPlanDone(rec) ? 'plan done' : `${rec.at ?? 1}/${rec.plan.length}`
}

export function nowText(rec: SessionRecord): string | undefined {
  if (rec.plan === undefined) return rec.step
  return isPlanDone(rec) ? 'plan done' : rec.plan[(rec.at ?? 1) - 1]
}

export const nextText = (rec: SessionRecord): string | undefined => rec.plan?.[rec.at ?? 1] ?? rec.next

// Work moved on without a status call: a pull request, or several commits.
export function statusBehind(rec: SessionRecord): string | undefined {
  const since = rec.statusAt
  if (since === undefined) return undefined
  const after = rec.artifacts.filter(a => a.at > since)
  if (after.some(a => a.kind === 'pr')) return 'status behind: PR'
  const commits = after.filter(a => a.kind === 'commit').length
  return commits >= LIMITS.behindCommits ? `status behind: ${commits} commits` : undefined
}

// The tool's reply: it hands the position back to a model that lost its plan to a compaction.
export function statusReply(rec: SessionRecord): string {
  const next = nextText(rec)
  return ['ok', position(rec), next === undefined ? undefined : `next: ${next}`]
    .filter((part): part is string => part !== undefined)
    .join(' · ')
}

const COUNTED = [
  ['commit', 'commit', 'commits'], ['push', 'push', 'pushes'], ['pr', 'PR', 'PRs'],
  ['doc', 'doc', 'docs'], ['file', 'file', 'files'], ['artifact', 'artifact', 'artifacts'],
] as const

// What was produced while row `index` was running: from its start to the next row's start,
// or to its own end when it is the last row.
export function rowCounts(rec: SessionRecord, index: number): string {
  const log = rec.log ?? []
  const row = log[index]
  if (row === undefined) return ''
  // With no later row, a closed one ends where it ended, so later work is not filed under it.
  const end = log[index + 1]?.startedAt ?? row.endedAt ?? Number.POSITIVE_INFINITY
  const inRow: Artifact[] = rec.artifacts.filter(a => a.at >= row.startedAt && a.at < end)
  return COUNTED.flatMap(([kind, one, many]) => {
    const found = inRow.filter(a => a.kind === kind)
    if (found.length === 0) return []
    if (kind === 'pr') return found.map(a => (a.kind === 'pr' ? `PR #${a.number}` : '')).reverse()
    return [`${found.length} ${found.length === 1 ? one : many}`]
  }).join(' · ')
}
