/** Formatting helpers shared across pages. */

import { queueName } from '../services/gameData'

/** Format a 0..1 ratio as a percentage; empty values show 0.0 %. */
export function formatPercent(rate: number): string {
  if (!Number.isFinite(rate)) return '0.0%'
  return `${(rate * 100).toFixed(1)}%`
}

/** Format an ISO timestamp (or null) for table cells. */
export function formatDate(iso: string | null): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Queue id → human name from static game data, falling back to the raw id. */
export function formatQueue(queueId: number | null | undefined): string {
  if (queueId === null || queueId === undefined) return '—'
  return queueName(queueId) ?? `#${queueId}`
}

/**
 * Team id → label. 100 is the blue side and 200 the red side; passing the
 * user's team id relabels that side as "Your team".
 */
export function formatTeam(teamId: number | null, userTeamId: number | null = null): string {
  if (teamId === null) return '—'
  if (userTeamId !== null && teamId === userTeamId) return 'Your team'
  if (teamId === 100) return 'Blue team'
  if (teamId === 200) return 'Red team'
  return `Team ${teamId}`
}

export function formatPosition(position: string | null): string {
  if (!position) return '—'
  return position.charAt(0) + position.slice(1).toLowerCase()
}

export const SWAP_STATUS_LABELS: Record<string, string> = {
  accepted: 'Accepted',
  rejected: 'Rejected',
  pending: 'Pending',
  none: 'No swap',
}

export function formatResult(win: boolean | null): string {
  if (win === null) return 'Unknown'
  return win ? 'Win' : 'Loss'
}
