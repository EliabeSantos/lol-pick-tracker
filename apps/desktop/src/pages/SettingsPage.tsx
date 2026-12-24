import { useState } from 'react'
import { useCoreQuery } from '../hooks/useCoreQuery'
import { coreRequest } from '../services/coreClient'
import type { AppSettings, SettingsUpdatePayload } from '../types/core'
import ErrorState from '../components/ErrorState'
import LoadingState from '../components/LoadingState'
import { getLocale, resolveLocale, setLocale, t, translateCollectorDetail } from '../i18n'

type SaveState = 'idle' | 'saving' | 'saved' | 'error'
type CollectorChoice = 'none' | 'mock' | 'lcu'

function toCollectorChoice(value: string): CollectorChoice {
  return value === 'mock' || value === 'lcu' ? value : 'none'
}

export default function SettingsPage() {
  const { data, error, loading, reload } = useCoreQuery<AppSettings>('settings.get')
  const [saveState, setSaveState] = useState<SaveState>('idle')
  const [saveError, setSaveError] = useState<string | null>(null)
  // `null` means "not edited yet" — the field then mirrors the loaded value.
  const [puuidDraft, setPuuidDraft] = useState<string | null>(null)
  const [collectorDraft, setCollectorDraft] = useState<CollectorChoice | null>(null)

  if (loading && !data) return <LoadingState label={t('common.loadingSettings')} />
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (!data) return null

  const puuidValue = puuidDraft ?? data.user_puuid ?? ''
  const collectorValue = collectorDraft ?? toCollectorChoice(data.collector)

  const save = async () => {
    setSaveState('saving')
    setSaveError(null)
    const payload: SettingsUpdatePayload = {
      user_puuid: puuidValue.trim() === '' ? null : puuidValue.trim(),
      collector: collectorValue,
    }
    try {
      await coreRequest<AppSettings>('settings.update', { ...payload })
      setPuuidDraft(null)
      setCollectorDraft(null)
      setSaveState('saved')
      reload()
    } catch (err) {
      setSaveState('error')
      setSaveError(err instanceof Error ? err.message : String(err))
    }
  }

  const lcuRunning = data.lcu.running
  const collectorLabel =
    data.collector === 'mock' ? t('settings.mockCollector') : data.collector === 'lcu' ? t('settings.lcuCollector') : t('settings.disabled')

  return (
    <div className="page">
      <header className="page__header">
        <h1>{t('page.settings')}</h1>
        <p className="page__subtitle">{t('settings.subtitle')}</p>
      </header>

      <section className="panel" aria-label={t('settings.application')}>
        <h2 className="panel__title">{t('settings.application')}</h2>
        <dl className="detail-list">
          <div className="detail-list__row">
            <dt>{t('settings.version')}</dt>
            <dd className="mono" data-testid="app-version">
              {data.app_version}
            </dd>
          </div>
          <div className="detail-list__row">
            <dt>{t('settings.leagueConnection')}</dt>
            <dd>
              <span
                className={`status-dot ${lcuRunning ? 'status-dot--on' : 'status-dot--off'}`}
                aria-hidden="true"
              />
              <span data-testid="lcu-status">
                {lcuRunning ? t('settings.detected') : t('settings.notDetected')}
              </span>
            </dd>
          </div>
          <div className="detail-list__row">
            <dt>{t('settings.lockfile')}</dt>
            <dd className="mono">{data.lcu.lockfile_path}</dd>
          </div>
          <div className="detail-list__row">
            <dt>{t('settings.activeCollector')}</dt>
            <dd>
              <span className="mono">{collectorLabel}</span>
              <span className="detail-list__dim">
                {data.collector_running ? t('settings.running') : t('settings.stopped')}
              </span>
            </dd>
          </div>
          {data.collector_detail && (
            <div className="detail-list__row">
              <dt>{t('settings.collectorStatus')}</dt>
              <dd data-testid="collector-detail">{translateCollectorDetail(data.collector_detail)}</dd>
            </div>
          )}
        </dl>
      </section>

      <section className="panel" aria-label={t('settings.dataStorage')}>
        <h2 className="panel__title">{t('settings.dataStorage')}</h2>
        <dl className="detail-list">
          <div className="detail-list__row">
            <dt>{t('settings.dataDirectory')}</dt>
            <dd className="mono" data-testid="data-dir">
              {data.data_dir}
            </dd>
          </div>
          <div className="detail-list__row">
            <dt>{t('settings.databaseFile')}</dt>
            <dd className="mono" data-testid="db-path">
              {data.db_path}
            </dd>
          </div>
        </dl>
        <p className="panel__note">
          {t('settings.localStorageNote')}
        </p>
      </section>

      <section className="panel" aria-label={t('settings.configuration')}>
        <h2 className="panel__title">{t('settings.configuration')}</h2>

        <div className="form-field">
          <label htmlFor="settings-puuid">{t('settings.puuid')}</label>
          <input
            id="settings-puuid"
            type="text"
            value={puuidValue}
            placeholder={t('settings.puuidPlaceholder')}
            onChange={(event) => setPuuidDraft(event.target.value)}
            autoComplete="off"
            spellCheck={false}
            aria-describedby="settings-puuid-hint"
          />
          <small id="settings-puuid-hint">
            {t('settings.puuidHint')}
          </small>
        </div>

        <div className="form-field">
          <label htmlFor="settings-collector">{t('settings.eventCollector')}</label>
          <select
            id="settings-collector"
            value={collectorValue}
            onChange={(event) => setCollectorDraft(toCollectorChoice(event.target.value))}
            aria-describedby="settings-collector-hint"
          >
            <option value="none">{t('settings.disabled')}</option>
            <option value="mock">{t('settings.mockCollector')}</option>
            <option value="lcu">{t('settings.lcuCollector')}</option>
          </select>
          <small id="settings-collector-hint">
            {t('settings.collectorHint')}
          </small>
        </div>

        <div className="form-field">
          <label htmlFor="settings-language">{t('settings.interfaceLanguage')}</label>
          <select
            id="settings-language"
            value={getLocale()}
            onChange={(event) => setLocale(resolveLocale([event.target.value]))}
          >
            <option value="en">{t('settings.languageEnglish')}</option>
            <option value="pt-BR">{t('settings.languagePortuguese')}</option>
          </select>
        </div>

        <div className="form-actions">
          <button
            type="button"
            className="button button--primary"
            onClick={() => void save()}
            disabled={saveState === 'saving'}
          >
            {saveState === 'saving' ? t('settings.saving') : t('settings.save')}
          </button>
          {saveState === 'saved' ? (
            <span className="form-actions__ok" role="status">
              {t('settings.saved')}
            </span>
          ) : null}
          {saveState === 'error' ? (
            <span className="form-actions__error" role="alert">
              {saveError}
            </span>
          ) : null}
        </div>
      </section>
    </div>
  )
}
