// Limits and text cutting, shared by record.ts and timeline.ts without an import cycle. Pure, no `$`.
import { clusters } from './cells'

export const LIMITS = {
  goal: 80,
  step: 60,
  next: 60,
  firstPrompt: 80,
  artifacts: 100,
  sessions: 50,
  trimArtifacts: 50,
  trimSessions: 40,
  planSteps: 7,
  planStep: 48,
  waitingItems: 3,
  waitingItem: 60,
  rows: 30,
  shownRows: 8,
  promptMin: 20,
  promptTitle: 48,
  behindCommits: 3,
} as const

// Control characters (C0, DEL, C1): an ESC or BEL in stored text must never reach the terminal.
const CONTROL = /[\u0000-\u001f\u007f-\u009f]/g

// Flattens whitespace to single spaces, drops control characters, then cuts to `max` UTF-16 units
// including the ellipsis, between clusters: never half an emoji.
export function truncate(text: string, max: number): string {
  const flat = text.replace(/\s+/g, ' ').replace(CONTROL, '').trim()
  if (flat.length <= max) return flat
  let kept = ''
  for (const cluster of clusters(flat)) {
    if (kept.length + cluster.length > max - 1) break
    kept += cluster
  }
  return `${kept}…`
}
