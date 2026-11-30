import type { EngineInterface } from 'claude-code'
import type { Row, SessionRecord } from '../types'
import { cellWidth } from './cells'
import { LIMITS } from './text'
import { nowText, openRow, rowCounts, statusBehind } from './timeline'

// The timeline sections of the pane: Done, Now, Next, Waiting on you. Pure view builder, no `$`.
type Els = Pick<ReturnType<EngineInterface['ui']['resolve']>, 'Box' | 'Text' | 'Button'>
export type TimelineData = {
  rec: SessionRecord
  isEarlierOpen: boolean
  now: number
  columns: number
}

function span(ms: number): string {
  const minutes = Math.max(0, Math.floor(ms / 60_000))
  if (minutes < 1) return '<1m'
  if (minutes < 60) return `${minutes}m`
  return minutes < 48 * 60 ? `${Math.floor(minutes / 60)}h` : `${Math.floor(minutes / 1440)}d`
}

// Title and right-hand column on one line when both fit; else the column is dropped and the title wraps.
function sideBySide(left: string, right: string, columns: number): string {
  const gap = columns - cellWidth(left) - cellWidth(right)
  return right === '' || gap < 2 ? left : `${left}${' '.repeat(gap)}${right}`
}

export function timelineView({ Box, Text, Button }: Els, d: TimelineData, onToggleEarlier: () => void) {
  const { rec, columns } = d
  const log = rec.log ?? []
  const isBehind = statusBehind(rec) !== undefined
  const line = (key: string, text: string, isDim = false) => (
    <Text key={key} wrap="wrap" dimColor={isDim}>{text}</Text>
  )
  const heading = (title: string) => <Text key={`h-${title}`} bold>{title}</Text>

  const done = log.map((row, index) => ({ row, index })).filter(x => x.row.endedAt !== undefined)
  const folded = Math.max(0, done.length - LIMITS.shownRows)
  const shown = d.isEarlierOpen ? done : done.slice(folded)
  const isFromPrompts = rec.statusAt === undefined && done.every(x => x.row.source === 'prompt')
  const doneRows = done.length === 0 ? [] : [
    heading(isFromPrompts ? 'DONE (from your prompts)' : 'DONE'),
    ...(folded > 0
      ? [<Button key="earlier" plain dimColor label={d.isEarlierOpen ? '▾ fold earlier' : `▸ ${folded} earlier`}
          onPress={onToggleEarlier} />]
      : []),
    ...shown.map(({ row, index }) => line(`d-${index}`, sideBySide(`✓ ${row.title}`, rowCounts(rec, index), columns))),
  ]

  const open: Row | undefined = openRow(rec)
  const title = open?.title ?? nowText(rec)
  const counts = open === undefined ? '' : rowCounts(rec, log.indexOf(open))
  // A finished plan is said by the header line, so it gets no Now section.
  const isPlanDone = rec.plan !== undefined && (rec.at ?? 1) > rec.plan.length
  const nowRows = title === undefined || isPlanDone ? [] : [
    heading('NOW'),
    line('now', sideBySide(`▸ ${title}`, open === undefined ? '' : span(d.now - open.startedAt), columns), isBehind),
    ...(rec.plan !== undefined && rec.step !== undefined ? [line('now-step', `  ${rec.step}`, true)] : []),
    ...(counts === '' ? [] : [line('now-counts', `  ${counts}`, true)]),
  ]

  const following = rec.plan?.slice(rec.at ?? 1) ?? []
  const upcoming = [
    ...following.map(item => `○ ${item}`),
    ...(rec.next === undefined ? [] : [rec.plan === undefined ? `○ ${rec.next}` : `note: ${rec.next}`]),
  ]
  const nextRows = [
    heading('NEXT'),
    ...upcoming.map((text, i) => line(`n-${i}`, text, isBehind)),
    ...(upcoming.length === 0 && !isPlanDone ? [line('n-none', 'not reported', true)] : []),
  ]

  const waitingRows = rec.waiting === undefined ? [] : [
    heading('WAITING ON YOU'),
    ...rec.waiting.map((item, i) => line(`w-${i}`, `! ${item}`, isBehind)),
  ]

  return <Box key="timeline" flexDirection="column">{[...doneRows, ...nowRows, ...nextRows, ...waitingRows]}</Box>
}
