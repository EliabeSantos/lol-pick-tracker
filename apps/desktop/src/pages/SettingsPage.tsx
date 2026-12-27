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
  const [puuidDraft, setPuuidDraft] = useState<string | null>(null)
  const [collectorDraft, setCollectorDraft] = useState<CollectorChoice | null>(null)

  if (loading && !data) return <LoadingState label={t('common.loadingSettings')} />
  if (error) return <ErrorState message={error} onRetry={reload} />
  if (!data) return null

  const originalPuuid = data.user_puuid ?? ''
  const originalCollector = toCollectorChoice(data.collector)
  const puuidValue = puuidDraft ?? originalPuuid
  const collectorValue = collectorDraft ?? originalCollector
  const hasChanges = puuidValue.trim() !== originalPuuid.trim() || collectorValue !== originalCollector
  const lcuRunning = data.lcu.running
  const collectorLabel =
    data.collector === 'mock' ? t('settings.mockCollector') : data.collector === 'lcu' ? t('settings.lcuCollector') : t('settings.disabled')

  const discard = () => {
    setPuuidDraft(null)
    setCollectorDraft(null)
    setSaveState('idle')
    setSaveError(null)
  }

  const save = async () => {
    if (!hasChanges) return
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

  return (
    <div className="page page--settings">
      <header className="page__header">
        <div>
          <h1>{t('page.settings')}</h1>
          <p className="page__subtitle">{t('settings.subtitle')}</p>
        </div>
        <span className="page__version" data-testid="app-version">{data.app_version}</span>
      </header>

      <div className="settings-layout">
        <div className="settings-layout__main">
          <section className="panel settings-status" aria-label={t('settings.application')}>
            <div className="section-heading">
              <div>
                <h2>{t('settings.application')}</h2>
                <p>{t('settings.statusSubtitle')}</p>
              </div>
              <span className={`connection-pill${lcuRunning ? ' connection-pill--online' : ' connection-pill--offline'}`}>
                <span className="status-dot" aria-hidden="true" />
                <span data-testid="lcu-status">{lcuRunning ? t('settings.detected') : t('settings.notDetected')}</span>
              </span>
            </div>

            <dl className="settings-facts">
              <div className="settings-facts__item">
                <dt>{t('settings.activeCollector')}</dt>
                <dd>
                  <strong>{collectorLabel}</strong>
                  <span className={`collector-state${data.collector_running ? ' collector-state--running' : ''}`}>
                    {data.collector_running ? t('settings.running') : t('settings.stopped')}
                  </span>
                </dd>
              </div>
              <div className="settings-facts__item">
                <dt>{t('settings.version')}</dt>
                <dd className="mono">{data.app_version}</dd>
              </div>
              <div className="settings-facts__item settings-facts__item--wide">
                <dt>{t('settings.lockfile')}</dt>
                <dd className="mono" title={data.lcu.lockfile_path}>{data.lcu.lockfile_path}</dd>
              </div>
              {data.collector_detail ? (
                <div className="settings-facts__item settings-facts__item--wide">
                  <dt>{t('settings.collectorStatus')}</dt>
                  <dd data-testid="collector-detail">{translateCollectorDetail(data.collector_detail)}</dd>
                </div>
              ) : null}
            </dl>

            {!lcuRunning ? <p className="settings-guidance" role="status">{t('settings.connectLeagueHelp')}</p> : null}
            {lcuRunning && collectorValue === 'lcu' && !data.collector_running ? (
              <p className="settings-guidance" role="status">{t('settings.startCollectorHelp')}</p>
            ) : null}
          </section>

          <section className="panel settings-configuration" aria-label={t('settings.configuration')}>
            <div className="section-heading">
              <div>
                <h2>{t('settings.configuration')}</h2>
                <p>{t('settings.configurationHint')}</p>
              </div>
              {hasChanges ? <span className="settings-dirty" role="status">{t('settings.unsaved')}</span> : null}
            </div>

            <div className="settings-form-grid">
              <div className="form-field">
                <label htmlFor="settings-puuid">{t('settings.puuid')}</label>
                <input
                  id="settings-puuid"
                  name="user-puuid"
                  type="text"
                  value={puuidValue}
                  placeholder={t('settings.puuidPlaceholder')}
                  onChange={(event) => { setPuuidDraft(event.target.value); setSaveState('idle'); setSaveError(null) }}
                  autoComplete="off"
                  spellCheck={false}
                  aria-describedby="settings-puuid-hint"
                />
                <small id="settings-puuid-hint">{t('settings.puuidHint')}</small>
              </div>

              <div className="form-field">
                <label htmlFor="settings-collector">{t('settings.eventCollector')}</label>
                <select
                  id="settings-collector"
                  name="event-collector"
                  value={collectorValue}
                  onChange={(event) => { setCollectorDraft(toCollectorChoice(event.target.value)); setSaveState('idle'); setSaveError(null) }}
                  aria-describedby="settings-collector-hint"
                >
                  <option value="none">{t('settings.disabled')}</option>
                  <option value="mock">{t('settings.mockCollector')}</option>
                  <option value="lcu">{t('settings.lcuCollector')}</option>
                </select>
                <small id="settings-collector-hint">{t('settings.collectorHint')}</small>
              </div>

              <div className="form-field settings-language-field">
                <label htmlFor="settings-language">{t('settings.interfaceLanguage')}</label>
                <select
                  id="settings-language"
                  name="interface-language"
                  value={getLocale()}
                  onChange={(event) => setLocale(resolveLocale([event.target.value]))}
                >
                  <option value="en">{t('settings.languageEnglish')}</option>
                  <option value="pt-BR">{t('settings.languagePortuguese')}</option>
                </select>
                <small>{t('settings.languageAppliesNow')}</small>
              </div>
            </div>

            <div className="form-actions">
              {hasChanges ? (
                <button type="button" className="button button--ghost" onClick={discard} disabled={saveState === 'saving'}>
                  {t('settings.discard')}
                </button>
              ) : null}
              <button
                type="button"
                className="button button--primary"
                onClick={() => void save()}
                disabled={!hasChanges || saveState === 'saving'}
              >
                {saveState === 'saving' ? t('settings.saving') : t('settings.save')}
              </button>
              {saveState === 'saved' ? <span className="form-actions__ok" role="status">{t('settings.saved')}</span> : null}
              {saveState === 'error' ? <span className="form-actions__error" role="alert">{saveError}</span> : null}
            </div>
          </section>
        </div>

        <aside className="panel settings-storage" aria-label={t('settings.dataStorage')}>
          <h2>{t('settings.dataStorage')}</h2>
          <p>{t('settings.localStorageNote')}</p>
          <dl className="settings-paths">
            <div>
              <dt>{t('settings.dataDirectory')}</dt>
              <dd className="mono" data-testid="data-dir" title={data.data_dir}>{data.data_dir}</dd>
            </div>
            <div>
              <dt>{t('settings.databaseFile')}</dt>
              <dd className="mono" data-testid="db-path" title={data.db_path}>{data.db_path}</dd>
            </div>
          </dl>
        </aside>
      </div>
    </div>
  )
}
