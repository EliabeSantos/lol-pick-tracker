import { useState, useEffect } from 'react'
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
  const [updateAvailable, setUpdateAvailable] = useState(false)
  const [checkingUpdate, setCheckingUpdate] = useState(false)

  useEffect(() => {
    const checkForUpdates = async () => {
      setCheckingUpdate(true)
      try {
        // Check if updater feature is available in this Tauri build
        if (!window.__TAURI__?.updater) {
          console.warn('Updater feature not enabled in this Tauri build')
          setCheckingUpdate(false)
          return
        }
        const result = await window.__TAURI__.updater.checkForUpdates()
        if (result) {
          setUpdateAvailable(result.updateAvailable)
        }
      } catch (error) {
        console.error('Error checking for updates:', error)
      } finally {
        setCheckingUpdate(false)
      }
    }
    checkForUpdates()
  }, [])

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
          {checkingUpdate && <p>Checking for updates…</p>}
          {updateAvailable && !checkingUpdate && (
            <p style={{ marginTop: '1rem' }}>
              Atualização disponível!{' '}
              <a
                href="#"
                onClick={() => window.__TAURI__.updater.downloadUpdate()}
                style={{ color: 'var(--primary)', textDecoration: 'underline' }}
              >
                Clique aqui para atualizar
              </a>
            </p>
          )}
        </div>
      </main>
    </div>
  )
}
