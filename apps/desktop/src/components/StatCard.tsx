import type { ReactNode } from 'react'

interface StatCardProps {
  label: string
  value: ReactNode
  hint?: string
  tone?: 'default' | 'positive' | 'negative' | 'muted'
}

export default function StatCard({ label, value, hint, tone = 'default' }: StatCardProps) {
  return (
    <article className={`stat-card stat-card--${tone}`}>
      <span className="stat-card__label">{label}</span>
      <strong className="stat-card__value" data-testid={`stat-${label}`}>
        {value}
      </strong>
      {hint ? <span className="stat-card__hint">{hint}</span> : null}
    </article>
  )
}
