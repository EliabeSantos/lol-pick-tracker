import { t } from '../i18n'

interface LoadingStateProps {
  label?: string
}

export default function LoadingState({ label = t('common.loading') }: LoadingStateProps) {
  return (
    <div className="loading-state" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}
