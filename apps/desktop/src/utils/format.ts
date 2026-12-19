/** Formatting helpers shared across pages. */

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

/** Champion ids are the only data we have until static champion data lands. */
export function formatChampion(id: number | null): string {
  return id === null ? '—' : `#${id}`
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
