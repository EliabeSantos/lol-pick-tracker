import { useState } from 'react'
import Sidebar, { type PageId } from './components/Sidebar'
import { t, type TranslationKey, useLocale } from './i18n'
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
        </div>
      </main>
    </div>
  )
}
