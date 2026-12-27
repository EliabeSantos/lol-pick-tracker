import { t } from '../i18n'

interface ErrorStateProps {
  title?: string
  message: string
  onRetry?: () => void
}

export default function ErrorState({
  title = t('error.title'),
  message,
  onRetry,
}: ErrorStateProps) {
  return (
    <div className="error-state" role="alert">
      <h3 className="error-state__title">{title}</h3>
      <p className="error-state__guidance">{t('error.guidance')}</p>
      <details className="error-state__details">
        <summary>{t('error.details')}</summary>
        <p className="error-state__message">{message}</p>
      </details>
      {onRetry ? (
        <button type="button" className="button button--primary" onClick={onRetry}>
          {t('common.tryAgain')}
        </button>
      ) : null}
    </div>
  )
}
