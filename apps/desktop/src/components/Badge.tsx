import type { ReactNode } from 'react'

export type BadgeVariant = 'accepted' | 'rejected' | 'pending' | 'none' | 'win' | 'loss' | 'unknown'

interface BadgeProps {
  variant: BadgeVariant
  children: ReactNode
}

const VARIANT_LABELS: Record<BadgeVariant, string> = {
  accepted: 'Accepted',
  rejected: 'Rejected',
  pending: 'Pending',
  none: 'No swap',
  win: 'Win',
  loss: 'Loss',
  unknown: 'Unknown',
}

export function badgeLabel(variant: BadgeVariant): string {
  return VARIANT_LABELS[variant]
}

export default function Badge({ variant, children }: BadgeProps) {
  return <span className={`badge badge--${variant}`}>{children}</span>
}
