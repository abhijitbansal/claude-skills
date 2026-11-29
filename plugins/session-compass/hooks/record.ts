import type { Artifact, SessionRecord } from '../types'
import { advanceLog, mergeLogs } from './timeline'
import { LIMITS, truncate } from './text'

export { LIMITS, truncate }

export type StatusInput = {
  goal?: string; step?: string; next?: string
  plan?: string[]; at?: number; waiting?: string[]
}
export type Where = { repo: string; worktree: string; branch: string }

const STRING_FIELDS = ['goal', 'step', 'next'] as const
const ALL_FIELDS = [...STRING_FIELDS, 'plan', 'at', 'waiting'] as const

export function basename(path: string): string {
  const parts = path.split('/').filter(Boolean)
  return parts[parts.length - 1] ?? path
}

export function newRecord(id: string, where: Where, now: number): SessionRecord {
  return { id, ...where, lastActive: now, artifacts: [] }
}

export function applyStatus(
  rec: SessionRecord,
  input: StatusInput,
  now: number,
): SessionRecord | { error: string } {
  if (!ALL_FIELDS.some(k => input[k] !== undefined)) {
    return {
      error: 'compass_status needs at least one field of: goal, step, next, plan, at, waiting (an empty string or list clears one)',
    }
  }
  // A field left out keeps its value; an empty (or blank) string clears it.
  const next: SessionRecord = { ...rec, statusAt: now, lastActive: now }
  for (const k of STRING_FIELDS) {
    const given = input[k]
    if (given === undefined) continue
    const value = given.trim()
    if (value === '') delete next[k]
    else next[k] = truncate(value, LIMITS[k])
  }
  const error = applyPlan(rec, next, input) ?? applyWaiting(next, input.waiting)
  if (error !== undefined) return { error }
  const log = advanceLog(rec, next, now)
  // `next` still holds the old log, so an emptied one must be dropped, not kept.
  if (log.length > 0) return { ...next, log }
  delete next.log
  return next
}

const cleanItems = (items: readonly string[], max: number): string[] =>
  items.map(item => truncate(item, max)).filter(item => item !== '')

const isSameList = (a: readonly string[] | undefined, b: readonly string[]): boolean =>
  a !== undefined && a.length === b.length && a.every((item, i) => item === b[i])

// Where a new plan sent without `at` stands: the same plan stays put; else follow the current
// item's text; else a plan in progress for the same goal is taken as a rewording (likely after
// a compaction) and keeps its number, within the new length; else it starts at 1.
function carriedAt(prev: SessionRecord, items: readonly string[], isSameGoal: boolean): number {
  const at = prev.at ?? 1
  if (isSameList(prev.plan, items)) return at
  const current = prev.plan?.[at - 1]
  const found = current === undefined ? -1 : items.indexOf(current)
  if (found >= 0) return found + 1
  const isInProgress = prev.plan !== undefined && at <= prev.plan.length
  return isSameGoal && isInProgress ? Math.min(at, items.length) : 1
}

// Writes plan and at onto `next` (a fresh copy of `prev`); answers a refusal message instead.
function applyPlan(prev: SessionRecord, next: SessionRecord, input: StatusInput): string | undefined {
  if (input.plan !== undefined) {
    const items = cleanItems(input.plan, LIMITS.planStep)
    if (items.length > LIMITS.planSteps) return `compass_status: plan takes at most ${LIMITS.planSteps} steps`
    if (new Set(items).size !== items.length) return 'compass_status: plan steps must differ'
    if (items.length === 0) {
      delete next.plan
      delete next.at
    } else {
      next.plan = items
      next.at = carriedAt(prev, items, next.goal === prev.goal)
    }
  }
  if (input.at === undefined) return undefined
  if (next.plan === undefined) return 'compass_status: at needs a plan'
  const last = next.plan.length + 1
  if (!Number.isInteger(input.at) || input.at < 1 || input.at > last) {
    return `compass_status: at must be a whole number from 1 to ${last}`
  }
  next.at = input.at
  return undefined
}

function applyWaiting(next: SessionRecord, waiting: readonly string[] | undefined): string | undefined {
  if (waiting === undefined) return undefined
  const items = cleanItems(waiting, LIMITS.waitingItem)
  if (items.length > LIMITS.waitingItems) return `compass_status: waiting takes at most ${LIMITS.waitingItems} items`
  if (items.length === 0) delete next.waiting
  else next.waiting = items
  return undefined
}

export function artifactKey(a: Artifact): string {
  switch (a.kind) {
    case 'artifact': return `artifact:${a.url}`
    case 'file': return `file:${a.path}`
    case 'doc': return `doc:${a.path}`
    case 'commit': return `commit:${a.sha}`
    case 'push': return `push:${a.remote}:${a.branch}`
    // A PR number repeats across repos; its URL does not. Older records may lack the URL.
    case 'pr': return a.url !== '' ? `pr:${a.url}` : `pr:${a.number}`
  }
}

export function addArtifact(rec: SessionRecord, a: Artifact): SessionRecord {
  const key = artifactKey(a)
  const rest = rec.artifacts.filter(x => artifactKey(x) !== key)
  return { ...rec, artifacts: [a, ...rest].slice(0, LIMITS.artifacts) }
}

// A record the store could not be read for starts empty; once the store answers,
// what was stored fills the empty fields and the artifacts merge, newest first.
export function mergeStored(cur: SessionRecord, stored: SessionRecord): SessionRecord {
  const base: SessionRecord = {
    ...cur,
    goal: cur.goal ?? stored.goal,
    step: cur.step ?? stored.step,
    next: cur.next ?? stored.next,
    firstPrompt: cur.firstPrompt ?? stored.firstPrompt,
    statusAt: cur.statusAt ?? stored.statusAt,
    waiting: cur.waiting ?? stored.waiting,
    // `plan` and `at` travel together, from one record.
    plan: cur.plan ?? stored.plan,
    at: cur.plan !== undefined ? cur.at : stored.at,
    log: mergeLogs(stored.log ?? [], cur.log ?? []),
    artifacts: [],
  }
  const oldestFirst = [...cur.artifacts, ...stored.artifacts].sort((a, b) => a.at - b.at)
  return oldestFirst.reduce(addArtifact, base)
}

export function capArtifacts(rec: SessionRecord, max: number): SessionRecord {
  return rec.artifacts.length <= max ? rec : { ...rec, artifacts: rec.artifacts.slice(0, max) }
}

export function touch(rec: SessionRecord, now: number): SessionRecord {
  return { ...rec, lastActive: now }
}

export function withFirstPrompt(rec: SessionRecord, text: string): SessionRecord {
  if (rec.firstPrompt !== undefined || text.trim() === '') return rec
  return { ...rec, firstPrompt: truncate(text, LIMITS.firstPrompt) }
}

export function orderIndex(
  index: readonly string[],
  id: string,
  max: number,
): { index: string[]; dropped: string[] } {
  const ordered = [id, ...index.filter(x => x !== id)]
  return { index: ordered.slice(0, max), dropped: ordered.slice(max) }
}

export function sortByActive(recs: readonly SessionRecord[]): SessionRecord[] {
  return [...recs].sort((a, b) => b.lastActive - a.lastActive)
}

export function ago(now: number, then: number): string {
  const minutes = Math.max(0, Math.round((now - then) / 60_000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.round(minutes / 60)
  if (hours < 48) return `${hours}h ago`
  return `${Math.round(hours / 24)}d ago`
}
