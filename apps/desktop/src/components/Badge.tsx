import type { ReactNode } from 'react'
import { t } from '../i18n'

export type BadgeVariant = 'accepted' | 'rejected' | 'pending' | 'none' | 'win' | 'loss' | 'unknown'

interface BadgeProps {
  variant: BadgeVariant
  children: ReactNode
}

const VARIANT_LABELS: Record<BadgeVariant, Parameters<typeof t>[0]> = {
  accepted: 'common.accepted',
  rejected: 'common.rejected',
  pending: 'common.pending',
  none: 'common.noSwap',
  win: 'common.win',
  loss: 'common.loss',
  unknown: 'common.unknown',
}

export function badgeLabel(variant: BadgeVariant): string {
  return t(VARIANT_LABELS[variant])
}

export default function Badge({ variant, children }: BadgeProps) {
  return <span className={`badge badge--${variant}`}>{children}</span>
}
