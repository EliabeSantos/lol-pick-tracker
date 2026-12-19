import { useState } from 'react'
import Sidebar, { type PageId } from './components/Sidebar'
import MatchHistoryPage from './pages/MatchHistoryPage'
import OverviewPage from './pages/OverviewPage'
import SettingsPage from './pages/SettingsPage'
import SwapStatsPage from './pages/SwapStatsPage'

const PAGE_TITLES: Record<PageId, string> = {
  overview: 'Overview',
  history: 'Match History',
  swaps: 'Swap Statistics',
  settings: 'Settings',
}

export default function App() {
  const [page, setPage] = useState<PageId>('overview')

  return (
    <div className="app-shell">
      <Sidebar active={page} onNavigate={setPage} />
      <main className="app-content" aria-labelledby="page-title">
        <h1 id="page-title" className="visually-hidden">
          {PAGE_TITLES[page]}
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
