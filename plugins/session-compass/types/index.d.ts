export type Artifact =
  | { kind: 'artifact'; title: string; url: string; at: number }
  | { kind: 'file'; path: string; at: number }
  | { kind: 'doc'; path: string; at: number }
  | { kind: 'commit'; sha: string; subject: string; branch: string; at: number }
  | { kind: 'push'; branch: string; remote: string; at: number }
  | { kind: 'pr'; url: string; number: number; at: number }

// A history row. No `endedAt`: it is running now. `isFresh`: no turn has completed since it opened.
export type Row = {
  title: string
  source: 'plan' | 'status' | 'prompt'
  startedAt: number
  endedAt?: number
  isFresh?: true
}

export type PrState =
  | 'draft' | 'open' | 'has conflicts' | 'changes requested'
  | 'checks failing' | 'checks running' | 'needs review' | 'blocked' | 'ready to merge'
export type OpenPr = { number: number; url: string; state: PrState }

export type SessionRecord = {
  id: string
  repo: string
  worktree: string
  branch: string
  goal?: string
  step?: string
  next?: string
  plan?: string[]
  at?: number
  // When the plan list last changed.
  planSince?: number
  waiting?: string[]
  log?: Row[]
  firstPrompt?: string
  statusAt?: number
  lastActive: number
  artifacts: Artifact[]
}

declare module 'claude-code' {
  interface PluginState {
    'session-compass': {
      record: SessionRecord | null
      tab: 'this' | 'all'
      expanded: boolean
      hidden: string | null
      earlier: boolean
      // `at` is the worktree and branch it was looked up for: elsewhere it is not shown.
      pr: (OpenPr & { at: string }) | null
    }
  }
}
