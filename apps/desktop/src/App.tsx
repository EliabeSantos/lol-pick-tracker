import { useState, useEffect } from 'react'
import { isTauri } from '@tauri-apps/api/core'
import { relaunch } from '@tauri-apps/plugin-process'
import { check, type Update } from '@tauri-apps/plugin-updater'
import Sidebar, { type PageId } from './components/Sidebar'
import { t, type TranslationKey } from './i18n'
import MatchHistoryPage from './pages/MatchHistoryPage'
import OverviewPage from './pages/OverviewPage'
import SettingsPage from './pages/SettingsPage'
import SwapStatsPage from './pages/SwapStatsPage'

const PAGE_TITLE_KEYS: Record<PageId, TranslationKey> = {
  overview: 'page.overview',
  history: 'page.history',
  swaps: 'page.swaps',
  settings: 'page.settings',
}

export default function App() {
  const [page, setPage] = useState<PageId>('overview')
  const [checkingUpdate, setCheckingUpdate] = useState(false)
  const [installingUpdate, setInstallingUpdate] = useState(false)
  const [installProgress, setInstallProgress] = useState<number | null>(null)
  const [updateError, setUpdateError] = useState<string | null>(null)
  const [update, setUpdate] = useState<Update | null>(null)

  useEffect(() => {
    if (!isTauri()) return
    let cancelled = false
    let checking = false
    let lastCheckAt = 0
    const checkForUpdates = async () => {
      if (cancelled || checking || Date.now() - lastCheckAt < 60_000) return
      checking = true
      lastCheckAt = Date.now()
      setCheckingUpdate(true)
      try {
        const result = await check()
        if (!cancelled) setUpdate(result)
      } catch (error) {
        console.warn('Could not check for app updates:', error)
      } finally {
        checking = false
        if (!cancelled) setCheckingUpdate(false)
      }
    }
    const refreshOnFocus = () => { void checkForUpdates() }
    const interval = window.setInterval(() => { void checkForUpdates() }, 15 * 60_000)
    window.addEventListener('focus', refreshOnFocus)
    void checkForUpdates()
    return () => {
      cancelled = true
      window.clearInterval(interval)
      window.removeEventListener('focus', refreshOnFocus)
    }
  }, [])

  const installUpdate = async () => {
    if (!update) return
    setUpdateError(null)
    setInstallingUpdate(true)
    setInstallProgress(null)
    let downloaded = 0
    let contentLength = 0
    try {
      await update.downloadAndInstall((event) => {
        if (event.event === 'Started') {
          contentLength = event.data.contentLength ?? 0
          setInstallProgress(contentLength > 0 ? 0 : null)
        } else if (event.event === 'Progress') {
          downloaded += event.data.chunkLength
          if (contentLength > 0) {
            setInstallProgress(Math.min(100, (downloaded / contentLength) * 100))
          }
        } else if (event.event === 'Finished') {
          setInstallProgress(100)
        }
      })
      await relaunch()
    } catch (error) {
      console.error('Could not install app update:', error)
      setUpdateError(error instanceof Error ? error.message : String(error))
      setInstallingUpdate(false)
      setInstallProgress(null)
    }
  }

  return (
    <div className="app-shell">
      <Sidebar active={page} onNavigate={setPage} />
      <main className="app-content" aria-labelledby="page-title">
        <h1 id="page-title" className="visually-hidden">
          {t(PAGE_TITLE_KEYS[page])}
        </h1>
        {/* key forces a fresh mount so each page re-reads from the core */}
        <div key={page} className="app-content__inner">
          {page === 'overview' ? <OverviewPage /> : null}
          {page === 'history' ? <MatchHistoryPage /> : null}
          {page === 'swaps' ? <SwapStatsPage /> : null}
          {page === 'settings' ? <SettingsPage /> : null}
          {checkingUpdate && <p className="updater-banner" role="status">{t('update.checking')}</p>}
          {update && !checkingUpdate && (
            <section className="updater-banner" aria-label={t('update.available', { version: update.version })}>
              <div className="updater-banner__message">
                <span>{t('update.available', { version: update.version })}</span>
                {installingUpdate && (
                  <span role="status">
                    {installProgress === null
                      ? t('update.installing')
                      : t('update.downloading', { percent: Math.floor(installProgress) })}
                  </span>
                )}
                {updateError && (
                  <span className="updater-banner__error" role="alert">
                    {t('update.installFailed', { error: updateError })}
                  </span>
                )}
              </div>
              <button className="button button--primary" type="button" disabled={installingUpdate} onClick={installUpdate}>
                {installingUpdate ? t('update.installing') : t('update.install')}
              </button>
            </section>
          )}
        </div>
      </main>
    </div>
  )
}
