/** Formatting helpers shared across pages. */

import { queueName } from '../services/gameData'
import { numberLocale, t } from '../i18n'

/** Format a 0..1 ratio as a percentage; empty values show 0.0 %. */
export function formatPercent(rate: number): string {
  const safeRate = Number.isFinite(rate) ? rate : 0
  return new Intl.NumberFormat(numberLocale(), {
    style: 'percent',
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(safeRate)
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat(numberLocale()).format(value)
}

/** Format an ISO timestamp (or null) for table cells. */
export function formatDate(iso: string | null): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString(numberLocale(), {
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
  const localizedQueues: Record<number, Parameters<typeof t>[0]> = {
    400: 'queue.normalDraft',
    420: 'queue.soloDuo',
    430: 'queue.normalBlind',
    440: 'queue.flex',
    450: 'queue.aram',
  }
  const queueKey = localizedQueues[queueId]
  return queueKey ? t(queueKey) : queueName(queueId) ?? `#${queueId}`
}

/**
 * Team id → label. 100 is the blue side and 200 the red side; passing the
 * user's team id relabels that side as "Your team".
 */
export function formatTeam(teamId: number | null, userTeamId: number | null = null): string {
  if (teamId === null) return '—'
  if (userTeamId !== null && teamId === userTeamId) return t('common.yourTeam')
  if (teamId === 100) return t('common.blueTeam')
  if (teamId === 200) return t('common.redTeam')
  return `${t('common.team')} ${teamId}`
}

export function formatPosition(position: string | null): string {
  if (!position) return '—'
  const normalized = position.toUpperCase()
  const keyByPosition: Record<string, Parameters<typeof t>[0]> = {
    TOP: 'position.top',
    JUNGLE: 'position.jungle',
    JUG: 'position.jungle',
    JG: 'position.jungle',
    MID: 'position.mid',
    MIDDLE: 'position.mid',
    BOTTOM: 'position.bottom',
    BOT: 'position.bottom',
    ADC: 'position.bottom',
    SUPPORT: 'position.support',
    UTILITY: 'position.support',
    SUP: 'position.support',
  }
  const key = keyByPosition[normalized]
  return key ? t(key) : t('position.unknown')
}

/** Swap status → localized label, resolved at call time. */
export function swapStatusLabel(status: string): string {
  switch (status) {
    case 'accepted':
      return t('common.accepted')
    case 'rejected':
      return t('common.rejected')
    case 'pending':
      return t('common.pending')
    case 'none':
      return t('common.noSwap')
    default:
      return status
  }
}

export function formatResult(win: boolean | null): string {
  if (win === null) return t('common.unknown')
  return win ? t('common.win') : t('common.loss')
}

export function formatGameMode(value: string | null): string | null {
  if (!value) return null
  if (value.toUpperCase() === 'CLASSIC') return t('gameMode.classic')
  return value
}
