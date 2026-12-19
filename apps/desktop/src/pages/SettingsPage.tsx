import { useState } from 'react'
import { useCoreQuery } from '../hooks/useCoreQuery'
import { coreRequest } from '../services/coreClient'
import type { AppSettings, SettingsUpdatePayload } from '../types/core'
import ErrorState from '../components/ErrorState'
import LoadingState from '../components/LoadingState'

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

  if (loading && !data) return <LoadingState label="Loading settings…" />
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

  return (
    <div className="page">
      <header className="page__header">
        <h1>Settings</h1>
        <p className="page__subtitle">Application status and local configuration.</p>
      </header>

      <section className="panel" aria-label="Application information">
        <h2 className="panel__title">Application</h2>
        <dl className="detail-list">
          <div className="detail-list__row">
            <dt>Application version</dt>
            <dd className="mono" data-testid="app-version">
              {data.app_version}
            </dd>
          </div>
          <div className="detail-list__row">
            <dt>League client connection</dt>
            <dd>
              <span
                className={`status-dot ${lcuRunning ? 'status-dot--on' : 'status-dot--off'}`}
                aria-hidden="true"
              />
              <span data-testid="lcu-status">
                {lcuRunning ? 'League client detected' : 'League client not detected'}
              </span>
            </dd>
          </div>
          <div className="detail-list__row">
            <dt>Lockfile</dt>
            <dd className="mono">{data.lcu.lockfile_path}</dd>
          </div>
          <div className="detail-list__row">
            <dt>Active collector</dt>
            <dd>
              <span className="mono">{data.collector}</span>
              <span className="detail-list__dim">
                {data.collector_running ? ' (running)' : ' (stopped)'}
              </span>
            </dd>
          </div>
          {data.collector_detail && (
            <div className="detail-list__row">
              <dt>Collector status</dt>
              <dd data-testid="collector-detail">{data.collector_detail}</dd>
            </div>
          )}
        </dl>
      </section>

      <section className="panel" aria-label="Data storage">
        <h2 className="panel__title">Data storage</h2>
        <dl className="detail-list">
          <div className="detail-list__row">
            <dt>Data directory</dt>
            <dd className="mono" data-testid="data-dir">
              {data.data_dir}
            </dd>
          </div>
          <div className="detail-list__row">
            <dt>Database file</dt>
            <dd className="mono" data-testid="db-path">
              {data.db_path}
            </dd>
          </div>
        </dl>
        <p className="panel__note">
          All data stays on this machine. Nothing is uploaded anywhere.
        </p>
      </section>

      <section className="panel" aria-label="Configuration">
        <h2 className="panel__title">Configuration</h2>

        <div className="form-field">
          <label htmlFor="settings-puuid">Your PUUID</label>
          <input
            id="settings-puuid"
            type="text"
            value={puuidValue}
            placeholder="Riot PUUID used to identify your rows"
            onChange={(event) => setPuuidDraft(event.target.value)}
            autoComplete="off"
            spellCheck={false}
            aria-describedby="settings-puuid-hint"
          />
          <small id="settings-puuid-hint">
            Optional. Used to attribute positions and champions to you in the match table.
          </small>
        </div>

        <div className="form-field">
          <label htmlFor="settings-collector">Event collector</label>
          <select
            id="settings-collector"
            value={collectorValue}
            onChange={(event) => setCollectorDraft(toCollectorChoice(event.target.value))}
            aria-describedby="settings-collector-hint"
          >
            <option value="none">Disabled</option>
            <option value="mock">Mock (scripted events, for testing)</option>
            <option value="lcu">League client (automatic swap detection)</option>
          </select>
          <small id="settings-collector-hint">
            Reads swap requests during champion select and records observed responses. It will not accept or decline requests. See docs/RIOT_COMPLIANCE.md.
          </small>
        </div>

        <div className="form-actions">
          <button
            type="button"
            className="button button--primary"
            onClick={() => void save()}
            disabled={saveState === 'saving'}
          >
            {saveState === 'saving' ? 'Saving…' : 'Save settings'}
          </button>
          {saveState === 'saved' ? (
            <span className="form-actions__ok" role="status">
              Saved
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
