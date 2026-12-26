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
  const [update, setUpdate] = useState<Update | null>(null)

  useEffect(() => {
    if (!isTauri()) return
    let cancelled = false
    const checkForUpdates = async () => {
      setCheckingUpdate(true)
      try {
        const result = await check()
        if (!cancelled) setUpdate(result)
      } catch (error) {
        console.warn('Could not check for app updates:', error)
      } finally {
        if (!cancelled) setCheckingUpdate(false)
      }
    }
    checkForUpdates()
    return () => {
      cancelled = true
    }
  }, [])

  const installUpdate = async () => {
    if (!update) return
    setInstallingUpdate(true)
    try {
      await update.downloadAndInstall()
      await relaunch()
    } catch (error) {
      console.error('Could not install app update:', error)
      setInstallingUpdate(false)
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
              <span>{t('update.available', { version: update.version })}</span>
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
