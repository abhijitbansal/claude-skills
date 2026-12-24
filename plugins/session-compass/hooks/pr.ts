import type { OpenPr, PrState } from '../types'

// The open pull request of the branch the session is on, read from `gh`. Pure, no `$`.
export const PR_ARGS = (repo: string, branch: string): string[] => [
  'pr', 'list', '--repo', repo, '--head', branch, '--state', 'open', '--limit', '20',
  '--json', 'number,url,isDraft,isCrossRepository,mergeable,mergeStateStatus,reviewDecision,statusCheckRollup',
]
// Names of the pushed branches HEAD sits on, for a worktree with no branch checked out.
export const AT_HEAD_ARGS = ['for-each-ref', '--points-at', 'HEAD', '--format=%(refname:lstrip=3)', 'refs/remotes/origin']
const NOT_A_TOPIC = new Set(['', 'HEAD', 'main', 'master'])

// `host/owner/name` from the URL of `origin`. Named outright because `gh` left to choose may ask
// another remote, which never had the branch. An ssh alias (no dot) names no host, so it is skipped.
export const repoOf = (url: string): string | undefined => {
  const m = /^(?:https?:\/\/|ssh:\/\/)?(?:[^/\s@]+@)?([\w-]+(?:\.[\w-]+)+)(?::\d+\/|[/:])([\w.-]+)\/([\w.-]+?)(?:\.git)?\/?$/.exec(url.trim())
  return m === null ? undefined : `${m[1]}/${m[2]}/${m[3]}`
}

export const branchAtHead = (refs: string): string | undefined =>
  refs.split('\n').map(ref => ref.trim()).find(ref => !NOT_A_TOPIC.has(ref))

type Fields = Record<string, unknown>
const isFields = (v: unknown): v is Fields => typeof v === 'object' && v !== null && !Array.isArray(v)
const str = (v: unknown): string => (typeof v === 'string' ? v : '')

const PASSED = new Set(['SUCCESS', 'NEUTRAL', 'SKIPPED'])
const PENDING = new Set(['PENDING', 'EXPECTED'])

// Check runs carry status and conclusion, commit statuses one `state`. A rerun is listed beside
// the run it replaces, so only the newest of each name counts.
function checks(rollup: unknown): 'none' | 'failing' | 'running' | 'passed' {
  const newest = new Map<string, Fields>()
  for (const item of Array.isArray(rollup) ? rollup.filter(isFields) : []) {
    const name = `${str(item.workflowName)}/${str(item.name)}${str(item.context)}`
    const seen = newest.get(name)
    if (seen === undefined || str(item.startedAt) >= str(seen.startedAt)) newest.set(name, item)
  }
  if (newest.size === 0) return 'none'
  const results = [...newest.values()].map(item => {
    const state = str(item.state)
    if (state !== '') return PENDING.has(state) ? 'running' : PASSED.has(state) ? 'passed' : 'failing'
    if (item.status !== 'COMPLETED') return 'running'
    return PASSED.has(str(item.conclusion)) ? 'passed' : 'failing'
  })
  return results.includes('failing') ? 'failing' : results.includes('running') ? 'running' : 'passed'
}

function stateOf(pr: Fields): PrState {
  if (pr.isDraft === true) return 'draft'
  if (pr.mergeable === 'CONFLICTING') return 'has conflicts'
  if (pr.reviewDecision === 'CHANGES_REQUESTED') return 'changes requested'
  switch (checks(pr.statusCheckRollup)) {
    case 'failing': return 'checks failing'
    case 'running': return 'checks running'
    // Checks take a moment to appear after a push, so none is not the same as passed.
    case 'none': return 'open'
    case 'passed': return mergeState(pr)
  }
}

// GitHub works out whether a PR can merge in the background and says UNKNOWN until then.
function mergeState(pr: Fields): PrState {
  if (pr.reviewDecision === 'REVIEW_REQUIRED') return 'needs review'
  if (pr.mergeStateStatus === 'BLOCKED' || pr.mergeStateStatus === 'BEHIND') return 'blocked'
  return pr.mergeable === 'MERGEABLE' ? 'ready to merge' : 'open'
}

/** null: none is open. undefined: the answer could not be read, so nothing is known. */
export function parsePr(stdout: string): OpenPr | null | undefined {
  let rows: unknown
  try {
    rows = JSON.parse(stdout)
  } catch {
    return undefined
  }
  if (!Array.isArray(rows)) return undefined
  // A fork's branch may share the name.
  const own = rows.find(row => isFields(row) && row.isCrossRepository !== true) as Fields | undefined
  if (own === undefined) return null
  if (typeof own.number !== 'number' || !/^https:\/\/\S+$/.test(str(own.url))) return undefined
  return { number: own.number, url: str(own.url), state: stateOf(own) }
}

export const prLabel = (pr: OpenPr): string => `PR #${pr.number} ${pr.state}`

// How often one push, turn or start may lead to another look, a minute apart: up to an hour while
// checks run, twice while GitHub has yet to say.
export const recheckLimit = (state: PrState): number =>
  state === 'checks running' ? 60 : state === 'open' || state === 'blocked' ? 2 : 0
