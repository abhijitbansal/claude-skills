import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'
import type { Artifact, OpenPr, SessionRecord } from '../types'
import { bandView, formatBand, fullLines, goalKey, hintLabel } from './band'
import { capture } from './capture'
import { PANE_ID, paneView, type Tab } from './pane'
import { AT_HEAD_ARGS, PR_ARGS, branchAtHead, parsePr, recheckLimit, repoOf } from './pr'
import { addPromptRow, endTurn, statusReply } from './timeline'
import { GIT_TIMEOUT_MS, INDEX, PREFIX, isPartialRecord, isRecord, recordKey } from './io'
import {
  LIMITS, addArtifact, applyStatus, basename, capArtifacts, mergeStored, newRecord, orderIndex, sortByActive, touch, withFirstPrompt,
  type StatusInput, type Where,
} from './record'

// Atoms sit in this file: the host's state scan reads only atoms declared here.
const record = atom({ plugin: 'session-compass', key: 'record' } as const, null)
const tab = atom({ plugin: 'session-compass', key: 'tab' } as const, 'this' as Tab)
// Band view state, per session and never stored: `expanded` shows the full text; `hidden` holds the
// goal the band was hidden at (see goalKey) and keeps it hidden until the goal differs.
const expanded = atom({ plugin: 'session-compass', key: 'expanded' } as const, false)
const hidden = atom({ plugin: 'session-compass', key: 'hidden' } as const, null as string | null)
// Whether the pane shows every done row, not only the newest ones.
const earlier = atom({ plugin: 'session-compass', key: 'earlier' } as const, false)
// The branch's open pull request as GitHub last told it; never stored.
const openPr = atom({ plugin: 'session-compass', key: 'pr' } as const, null as (OpenPr & { at: string }) | null)
const BAND_USAGE = 'more (open or fold the full text), hide, show'

export const STATUS_TOOL_ID = 'mcp__session-compass__compass_status'
export const STATUS_TOOL_DESCRIPTION =
  'Record what this session is building (goal), where it stands (step), and what comes next. ' +
  'Call it when the goal is first clear and whenever the phase changes ' +
  '(spec, plan, implement, review, PR, done), not every turn. ' +
  'plan: the 3 to 7 major steps of the whole job, in order, in the user\'s words (not your task list); ' +
  'send it once agreed and again only when it changes, always with at. at: the number of the plan step ' +
  'in progress (plan length + 1 when all are done). waiting: what the user must do next; send [] once answered. ' +
  'Send this call along with your other tool calls, not as a turn of its own. ' +
  'A field left out keeps its value; an empty string or list clears it. ' +
  'For the main session only: a subagent call is refused.'
const STATUS_TOOL = {
  name: 'compass_status',
  description: STATUS_TOOL_DESCRIPTION,
  inputSchema: {
    type: 'object',
    properties: {
      goal: { type: 'string', description: 'What this session is building (up to 80 chars)' },
      step: { type: 'string', description: 'Where it stands now (up to 60 chars)' },
      next: { type: 'string', description: 'What comes next (up to 60 chars)' },
      plan: {
        type: 'array', items: { type: 'string' }, maxItems: 7,
        description: 'The major steps of the whole job, in order (3 to 7, each up to 48 chars, all different)',
      },
      at: { type: 'integer', minimum: 1, description: 'Plan step in progress, from 1; plan length + 1 means all done' },
      waiting: {
        type: 'array', items: { type: 'string' }, maxItems: 3,
        description: 'What needs the user (up to 3 items of 60 chars); [] once answered',
      },
    },
    additionalProperties: false,
  },
  isDeferred: false,
}
export const STATUS_TOOL_PROPERTIES = Object.keys(STATUS_TOOL.inputSchema.properties)
const REMINDER = {
  id: 'session-compass:reminder',
  text: 'Keep the session compass current with the compass_status tool when the goal or phase changes: ' +
    'send plan once the steps are agreed, move at as you advance, and list in waiting what the user must do.',
  scope: 'session',
} as const
const CAPTURED = new Set(['Artifact', 'SendUserFile', 'Write', 'Bash'])
const GIT_MOVE = /\bgit\s+(?:-C\s+\S+\s+)?(checkout|switch|worktree|commit|push)\b|\bgh\s+pr\s+checkout\b/
// Commands after which the branch's pull request may read differently.
const PR_TOUCH = /\bgit\s+(?:-C\s+\S+\s+)?push\b|\bgh\s+pr\s+(create|ready|merge|close|reopen|edit|review)\b/
const GH_TIMEOUT_MS = 10_000
const PR_EVERY_MS = 60_000
const FAILED_RETRIES = 2
// Tools that move the session into or out of a worktree.
const MOVE_TOOLS = new Set(['EnterWorktree', 'ExitWorktree'])

// `isPartial` accepts a record that lacks fields session.start can fill again (this session's own).
export async function loadRecord($: EngineInterface, id: string, isPartial = false): Promise<SessionRecord | undefined> {
  const raw = await $.store.get(recordKey(id))
  const isUsable = isPartial ? isPartialRecord(raw) : isRecord(raw)
  return isUsable ? (raw as SessionRecord) : undefined
}

// The index is last-write-wins across concurrent sessions, so it can lose an id
// whose record is still stored. Every read merges those back in, newest first.
export async function loadIndex($: EngineInterface): Promise<string[]> {
  const raw = await $.store.get(INDEX)
  const listed = Array.isArray(raw) ? raw.filter((x): x is string => typeof x === 'string') : []
  const known = new Set(listed)
  const missing = (await $.store.keys())
    .filter(k => k.startsWith(PREFIX)).map(k => k.slice(PREFIX.length)).filter(id => !known.has(id))
  if (missing.length === 0) return listed
  const recs = (await Promise.all([...listed, ...missing].map(id => loadRecord($, id)))).filter(isRecord)
  const sorted = sortByActive(recs).map(r => r.id)
  return [...sorted, ...listed.filter(id => !sorted.includes(id))]
}

async function writeAll($: EngineInterface, rec: SessionRecord, maxSessions: number): Promise<void> {
  await $.store.set(recordKey(rec.id), rec)
  const { index, dropped } = orderIndex(await loadIndex($), rec.id, maxSessions)
  for (const id of dropped) await $.store.delete(recordKey(id))
  await $.store.set(INDEX, index)
}

async function trimOthers($: EngineInterface, keepId: string): Promise<void> {
  for (const id of await loadIndex($)) {
    if (id === keepId) continue
    const other = await loadRecord($, id)
    if (other !== undefined && other.artifacts.length > LIMITS.trimArtifacts) {
      await $.store.set(recordKey(id), capArtifacts(other, LIMITS.trimArtifacts))
    }
  }
}

// Frees space before a retry: shrink the index, drop what falls off it, cap the
// artifacts of every session that stays.
async function freeSpace($: EngineInterface, keepId: string): Promise<void> {
  const { index, dropped } = orderIndex(await loadIndex($), keepId, LIMITS.trimSessions)
  for (const id of dropped) await $.store.delete(recordKey(id))
  await $.store.set(INDEX, index)
  await trimOthers($, keepId)
}

// While the start-time read failed twice, the atom holds a fresh record. Before
// the first write, try the store once more and fold what it holds into the atom.
async function verifyStore($: EngineInterface, state: Chain, rec: SessionRecord): Promise<SessionRecord> {
  if (!state.isStoreUnverified) return rec
  let stored: SessionRecord | undefined
  try {
    stored = await loadRecord($, rec.id)
  } catch {
    return rec
  }
  state.isStoreUnverified = false
  if (stored === undefined) return rec
  const merged = await update($, record, cur => (cur === null ? cur : mergeStored(cur, stored)))
  return merged ?? rec
}

export async function saveRecord($: EngineInterface, state: Chain, first: SessionRecord): Promise<void> {
  const rec = await verifyStore($, state, first)
  try {
    await writeAll($, rec, LIMITS.sessions)
  } catch {
    try {
      await freeSpace($, rec.id)
      await writeAll($, capArtifacts(rec, LIMITS.trimArtifacts), LIMITS.trimSessions)
    } catch (err) {
      $.ui.log(`session-compass: store write failed, kept in session only: ${String(err).slice(0, 120)}`)
    }
  }
}

export async function listSessions($: EngineInterface, excludeId: string): Promise<SessionRecord[]> {
  const ids = (await loadIndex($)).filter(id => id !== excludeId)
  const recs = await Promise.all(ids.map(id => loadRecord($, id)))
  return sortByActive(recs.filter(isRecord)).slice(0, LIMITS.sessions)
}

// What a command printed and how it exited; undefined when it could not run at all.
async function exec(
  $: EngineInterface, argv: readonly string[], timeoutMs: number, cwd?: string,
): Promise<{ isOk: boolean; out: string } | undefined> {
  try {
    const ran = await $.process.run([...argv], { timeoutMs, ...(cwd === undefined ? {} : { cwd }) })
    return { isOk: ran.exitCode === 0, out: ran.stdout.trim() }
  } catch {
    return undefined
  }
}

async function git($: EngineInterface, args: readonly string[]): Promise<string | undefined> {
  const ran = await exec($, ['git', ...args], GIT_TIMEOUT_MS)
  return ran?.isOk === true && ran.out !== '' ? ran.out : undefined
}

const whereKey = (rec: Where): string => `${rec.worktree}\n${rec.branch}`

// The open pull request of the branch this session works on: null when there is none, undefined
// when that could not be found out. With no branch checked out it is the pushed one HEAD sits on,
// or the one last pushed to. Only a branch that is on origin is asked about, and only there.
async function lookUpPr($: EngineInterface, rec: SessionRecord): Promise<OpenPr | null | undefined> {
  const at = (args: readonly string[]) => exec($, ['git', ...args], GIT_TIMEOUT_MS, rec.worktree)
  let branch: string | undefined = rec.branch
  if (branch === 'HEAD') {
    const refs = await at(AT_HEAD_ARGS)
    if (refs?.isOk !== true) return undefined
    const pushed = rec.artifacts.find(a => a.kind === 'push')
    branch = branchAtHead(refs.out) ?? (pushed?.kind === 'push' ? pushed.branch : undefined)
  }
  if (branch === undefined) return null
  const ref = await at(['rev-parse', '--verify', '--quiet', `refs/remotes/origin/${branch}`])
  const origin = await at(['remote', 'get-url', 'origin'])
  if (ref === undefined || origin === undefined) return undefined
  const repo = repoOf(origin.out)
  if (!ref.isOk || repo === undefined) return null
  const ran = await exec($, ['gh', ...PR_ARGS(repo, branch)], GH_TIMEOUT_MS, rec.worktree)
  return ran?.isOk === true ? parsePr(ran.out) : undefined
}

// A failed lookup keeps what is shown.
async function refreshPr($: EngineInterface, state: Chain): Promise<void> {
  const turn = ++state.prTurn
  state.prDue = undefined
  await state.chain
  const rec = await read($, record)
  if (rec === null || rec.branch === '' || rec.worktree === '') return
  state.prAt = await $.clock.now()
  const found = await lookUpPr($, rec)
  // A newer lookup answers for itself.
  if (turn !== state.prTurn) return
  if (found !== undefined) await update($, openPr, () => (found === null ? null : { ...found, at: whereKey(rec) }))
  const shown = await shownPr($, rec)
  // Each state has its own count, so a long wait for checks leaves the next state its looks.
  const kind = shown !== undefined && recheckLimit(shown.state) > 0 ? shown.state : found === undefined ? 'failed' : undefined
  if (kind === undefined) return
  const looks = state.prRechecks.get(kind) ?? 0
  if (looks < (kind === 'failed' ? FAILED_RETRIES : recheckLimit(kind))) {
    state.prRechecks.set(kind, looks + 1)
    await schedulePr($, state, PR_EVERY_MS)
  }
}

// Runs on the clock, outside the hook that asked, so nothing ever waits for GitHub.
async function schedulePr($: EngineInterface, state: Chain, delayMs: number): Promise<void> {
  const due = (await $.clock.now()) + delayMs
  // One is already coming sooner.
  if (state.prDue !== undefined && state.prDue <= due) return
  state.prTimer?.cancel()
  state.prDue = due
  state.prTimer = $.clock.after(delayMs, () => refreshPr($, state).catch(err => logPane($, 'pull request', err)))
}

// A start or a push begins a fresh run of looks; an answer still on its way is out of date.
async function lookAgain($: EngineInterface, state: Chain, delayMs: number): Promise<void> {
  state.prTurn += 1
  state.prRechecks.clear()
  await schedulePr($, state, delayMs)
}

// After a turn: now, or when a minute has passed since the last look.
async function lookAfterTurn($: EngineInterface, state: Chain): Promise<void> {
  state.prRechecks.clear()
  await schedulePr($, state, Math.max(0, state.prAt + PR_EVERY_MS - (await $.clock.now())))
}

async function shownPr($: EngineInterface, rec: SessionRecord | null): Promise<OpenPr | undefined> {
  const pr = await read($, openPr)
  return pr !== null && rec !== null && pr.at === whereKey(rec) ? pr : undefined
}

export async function locate($: EngineInterface, prev?: Where, startCwd?: string): Promise<Where> {
  const cwd = startCwd ?? (await $.session.cwd().catch(() => prev?.worktree ?? ''))
  const repoRoot = await $.session.repo().then(r => r?.root).catch(() => undefined)
  const worktree = (await git($, ['rev-parse', '--show-toplevel'])) ?? prev?.worktree ?? cwd
  const branch = (await git($, ['rev-parse', '--abbrev-ref', 'HEAD'])) ?? prev?.branch ?? ''
  const repo = repoRoot !== undefined ? basename(repoRoot) : prev?.repo ?? basename(worktree)
  return { repo, worktree, branch }
}

// The model supplies the input; a field of the wrong type counts as left out.
function parseStatus(input: Record<string, unknown>): StatusInput {
  const text = (v: unknown): string | undefined => (typeof v === 'string' ? v : undefined)
  const list = (v: unknown): string[] | undefined =>
    Array.isArray(v) && v.every(item => typeof item === 'string') ? (v as string[]) : undefined
  return {
    goal: text(input.goal), step: text(input.step), next: text(input.next),
    plan: list(input.plan), at: typeof input.at === 'number' ? input.at : undefined, waiting: list(input.waiting),
  }
}

// Loads the stored record for `id` (a resume lands on one that may hold a goal
// and artifacts) or starts a fresh one, puts it in the atom and saves it.
// Callers queue it so saves never interleave.
async function openRecord($: EngineInterface, state: Chain, id: string, startCwd?: string): Promise<SessionRecord> {
  const now = await $.clock.now()
  // A new load starts verified; a read that fails twice flips the flag until the store answers.
  state.isStoreUnverified = false
  let stored: SessionRecord | undefined
  try {
    stored = await loadRecord($, id, true).catch(() => loadRecord($, id, true))
  } catch (err) {
    state.isStoreUnverified = true
    $.ui.log(`session-compass: store read failed, starting fresh: ${String(err).slice(0, 120)}`)
  }
  const where = await locate($, stored, startCwd)
  const started = stored ? { ...stored, ...where, lastActive: now } : newRecord(id, where, now)
  await update($, record, () => started)
  if (!state.isStoreUnverified) await saveRecord($, state, started)
  return started
}

// The record for the session id the host names now. After a /clear or a resume
// the process goes on under a new id with no session.start, so the first write
// under that id opens its record here.
async function ensureRecord($: EngineInterface, state: Chain): Promise<SessionRecord> {
  const id = await $.session.id()
  const cur = await read($, record)
  return cur !== null && cur.id === id ? cur : openRecord($, state, id)
}

// Folds new artifacts (and a fresh branch, after a git move) into the record
// with CAS updates, then saves what was written. Callers queue it so saves never interleave.
async function applyCapture($: EngineInterface, state: Chain, found: Artifact[], isGitMove: boolean): Promise<void> {
  await ensureRecord($, state)
  let written = await update($, record, cur => (cur === null ? cur : found.reduce(addArtifact, cur)))
  if (written === null) return
  if (isGitMove) {
    const where = await locate($, written)
    written = await update($, record, cur => (cur === null ? cur : { ...cur, ...where }))
  }
  if (written !== null) await saveRecord($, state, written)
}

export type Chain = {
  chain: Promise<void>
  isStoreUnverified: boolean
  // The pull request lookup: which one is newest, when it ran, how often it has looked again, and the next one.
  prTurn: number
  prAt: number
  prRechecks: Map<string, number>
  prTimer?: { cancel: () => void }
  prDue?: number
}

async function touchRecord($: EngineInterface, state: Chain, change: (r: SessionRecord, now: number) => SessionRecord) {
  await queue(state, 'touch', async () => {
    await ensureRecord($, state)
    const now = await $.clock.now()
    const written = await update($, record, cur => (cur === null ? cur : change(cur, now)))
    if (written !== null) await saveRecord($, state, written)
  }, $).catch(() => undefined)
}

// Record writes run one at a time so store saves never interleave. The chain
// link is catch-wrapped so one failure never poisons it; the caller gets the
// job's own settled promise and decides what a failure means.
function queue(state: Chain, kind: string, job: () => Promise<void>, $: EngineInterface): Promise<void> {
  const run = state.chain.then(job)
  state.chain = run.catch((err: unknown) => {
    try {
      $.ui.log(`session-compass: ${kind} failed: ${String(err).slice(0, 120)}`)
    } catch {
      // a throwing log must not leave the chain rejected
    }
  })
  return run
}

function logPane($: EngineInterface, what: string, err: unknown): void {
  try {
    $.ui.log(`session-compass: pane ${what} failed: ${String(err).slice(0, 120)}`)
  } catch {
    // a throwing log must not become an unhandled rejection
  }
}

export const register: Register = on => {
  // One promise chain per load: capture passes run one at a time.
  const state: Chain = { chain: Promise.resolve(), isStoreUnverified: false, prTurn: 0, prAt: 0, prRechecks: new Map() }

  on('session.start', async ($, e, next) => {
    await $.tool.register(STATUS_TOOL)
    await $.command.register({
      name: 'compass',
      description: 'Open the session compass pane, or open (more), hide or show the band',
      argumentHint: '[more|hide|show]',
    })
    // View state is per session: a new session handled by this load starts shown and folded.
    await update($, expanded, () => false)
    await update($, hidden, () => null)
    await update($, earlier, () => false)
    const id = await $.session.id()
    await queue(state, 'start', async () => { await openRecord($, state, id, e.cwd) }, $).catch(() => undefined)
    await lookAgain($, state, 0)
    return next(e)
  }).catch(($, e, next) => {
    try {
      $.ui.log(`session-compass: start failed (the hook error is not passed to .catch)`)
    } catch {
      // a throwing log must not mask the original failure
    }
    return next(e)
  })

  // A /clear or resume ends this id while the process goes on under another, and
  // no session.start follows. Every write already saved the old record, so the
  // atom is emptied here (no git, no store: the exit bound is short) and the
  // next write opens the record for the new id (ensureRecord).
  on('session.end', async ($, e, next) => {
    const ended = await next(e)
    if (e.reason === 'clear' || e.reason === 'resume') {
      state.prAt = 0
      await queue(state, 'end', async () => {
        await update($, record, cur => (cur !== null && cur.id === e.sessionId ? null : cur))
      }, $).catch(() => undefined)
    }
    return ended
  }).catch(($, e, next) => next(e))

  on('prompt.submit', async ($, e, next) => {
    const ran = await next(e)
    // Only a prompt the person typed that entered as a new turn counts; a drop
    // or a peer/notification/plugin prompt changes nothing.
    const isPerson = e.origin === undefined || e.origin.kind === 'composer' || e.origin.kind === 'bridge'
    if (ran.drop === undefined && e.turnId === undefined && isPerson) {
      // A row stores what entered (`ran.text`, after any masking hook), and only what the
      // person typed and saw: no hidden prompt, no slash command.
      const typed = e.isMeta === true || e.command !== undefined ? '' : ran.text ?? ''
      await touchRecord($, state, (r, now) => touch(addPromptRow(withFirstPrompt(r, typed), typed, now), now))
    }
    return ran
  }).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    // A subagent's turn (agentId set) is not the main loop's.
    if (e.agentId === undefined) {
      await touchRecord($, state, (r, now) => touch(endTurn(r), now))
      await lookAfterTurn($, state)
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    // The compass band is up unless a survey takes its place or the person hid it at this goal.
    const rec = await read($, record)
    if (e.props.hasSurvey || rec === null) return next(e)
    if ((await read($, hidden)) === goalKey(rec)) return next(e)
    const columns = e.props.bodyColumns
    const pr = await shownPr($, rec)
    const line = formatBand(rec, columns, pr)
    const controls = {
      isOpen: await read($, expanded),
      full: fullLines(rec, pr),
      hint: hintLabel(columns),
      onToggle: () => { update($, expanded, v => !v).catch(err => logPane($, 'band expand', err)) },
    }
    return bandView($.ui.resolve(e), line, await next(e), controls)
  })

  on('command.run', { command: 'compass' }, async ($, e) => {
    const arg = e.args.trim().toLowerCase()
    if (arg === 'more') {
      if ((await read($, hidden)) === goalKey(await read($, record))) {
        return { text: 'Compass band is hidden. /compass show brings it back; then /compass more expands it.' }
      }
      const isOpen = await update($, expanded, v => !v)
      return { text: isOpen ? 'Compass band expanded. /compass more folds it.' : 'Compass band folded.' }
    }
    if (arg === 'hide') {
      const key = goalKey(await read($, record))
      await update($, hidden, () => key)
      await update($, expanded, () => false)
      return { text: 'Compass band hidden until the goal changes. /compass show brings it back.' }
    }
    if (arg === 'show') {
      await update($, hidden, () => null)
      return { text: 'Compass band shown.' }
    }
    if (arg !== '') return { text: `Unknown argument "${arg.slice(0, 40)}". /compass takes: ${BAND_USAGE}; no argument opens the pane.` }
    await $.ui.open({ id: PANE_ID, title: 'Compass', columns: 50 })
    return { text: 'Compass opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE_ID }, async ($, e) => {
    const shown = await read($, tab)
    const rec = await read($, record)
    // A corrupt or missing index never crashes the pane: loadIndex rebuilds from session keys.
    let isOthersUnreadable = false
    const others = shown === 'all'
      ? await listSessions($, rec?.id ?? '').catch((err: unknown) => {
          isOthersUnreadable = true
          $.ui.log(`session-compass: could not read other sessions: ${String(err).slice(0, 120)}`)
          return []
        })
      : []
    return paneView($.ui.resolve(e), {
      tab: shown, rec, pr: await shownPr($, rec), others, isOthersUnreadable, now: await $.clock.now(), columns: e.props.bodyColumns,
      isEarlierOpen: await read($, earlier),
    }, {
      onTab: next => { update($, tab, () => next).catch(err => logPane($, 'tab change', err)) },
      onToggleEarlier: () => { update($, earlier, v => !v).catch(err => logPane($, 'earlier rows', err)) },
      onCopy: text => {
        $.ui.copy({ text, surface: e.surface }).then(
          done => { if (!done.isCopied) $.ui.toast(`Copy failed: ${done.reason}`) },
          err => logPane($, 'copy', err),
        )
      },
    })
  })

  on('tool.call', { tool: STATUS_TOOL_ID }, async ($, e) => {
    // A subagent's status would overwrite the main session's goal, step and next.
    if (e.agentId !== undefined) return { deny: 'session-compass: compass_status is for the main session only' }
    const input = parseStatus(e as unknown as Record<string, unknown>)
    const outcome: { deny?: string; reply?: string } = {}
    const done = await queue(state, 'status', async () => {
      await ensureRecord($, state)
      const now = await $.clock.now()
      let error: string | undefined
      let before: string | undefined
      const written = await update($, record, cur => {
        error = undefined
        before = cur?.goal
        if (cur === null) return cur
        const out = applyStatus(cur, input, now)
        if ('error' in out) {
          error = out.error
          return cur
        }
        return out
      })
      if (written === null) outcome.deny = 'session-compass: no session record yet'
      else if (error !== undefined) outcome.deny = error
      else {
        await saveRecord($, state, written)
        outcome.reply = statusReply(written)
        // A new goal brings a hidden band back for good, even if the old text returns later.
        if (written.goal !== before && (await read($, hidden)) !== null) await update($, hidden, () => null)
      }
    }, $).then(() => true, () => false)
    if (!done) return { deny: 'session-compass: status not saved, try again' }
    // A registered tool's result is read like an MCP tool's: a string or content
    // blocks. An object here fails the host's shape check and the status is lost.
    return outcome.deny === undefined ? { result: outcome.reply ?? 'ok' } : { deny: outcome.deny }
  }).catch(($, e, next) => (next.called ? next(e) : { deny: 'session compass is busy; try again' }))

  on('tool.call', async ($, e, next) => {
    const tool = String(e.tool)
    // An artifact is timed from when its call began: a status sent beside a commit must not
    // come out older than the commit and read as behind.
    const startedAt = CAPTURED.has(tool) ? await $.clock.now() : 0
    const ran = await next(e)
    const isMoveTool = MOVE_TOOLS.has(tool)
    if ((!CAPTURED.has(tool) && !isMoveTool) || ran.deny !== undefined) return ran
    const input = e as unknown as Record<string, unknown>
    let found: Artifact[] = []
    try {
      found = capture({ tool, input, result: ran.result, isError: ran.isError === true, now: startedAt })
    } catch (err) {
      $.ui.log(`session-compass: capture failed: ${String(err).slice(0, 120)}`)
    }
    // A subagent's git move happens in its own worktree: it must not relocate this session.
    // locate() runs git with no cwd, which the host resolves to the session's current directory.
    const command = typeof input.command === 'string' ? input.command : ''
    const isMove = (tool === 'Bash' && GIT_MOVE.test(command)) || (isMoveTool && ran.isError !== true)
    const isGitMove = input.agentId === undefined && isMove
    // A second after the push or gh call, so GitHub has it.
    if (isGitMove || (tool === 'Bash' && PR_TOUCH.test(command))) await lookAgain($, state, 1_000)
    // Decided before waiting: a call that captures nothing never queues behind the chain.
    if (found.length === 0 && !isGitMove) return ran
    await queue(state, 'capture', () => applyCapture($, state, found, isGitMove), $).catch(() => undefined)
    return ran
  }).catch(($, e, next) => next(e))

  on('prompt.compose', async ($, e, next) => {
    const composed = await next(e)
    return { sections: [...composed.sections, REMINDER] }
  })
}
