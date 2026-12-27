import type { ReactElement } from 'react'
import { t, type TranslationKey } from '../i18n'

export type PageId = 'overview' | 'history' | 'swaps' | 'settings'

interface NavItem {
  id: PageId
  label: TranslationKey
  icon: ReactElement
}

const ICON_PROPS = {
  width: 16,
  height: 16,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.7,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
}

const NAV_ITEMS: NavItem[] = [
  {
    id: 'overview',
    label: 'page.overview',
    icon: <svg {...ICON_PROPS} aria-hidden="true"><path d="M3 12h8V4H3zM13 20h8v-8h-8zM13 4h8v4h-8zM3 16h8v4H3z" /></svg>,
  },
  {
    id: 'history',
    label: 'page.history',
    icon: <svg {...ICON_PROPS} aria-hidden="true"><path d="M4 5h16M4 12h16M4 19h16" /><circle cx="2" cy="5" r=".6" fill="currentColor" /><circle cx="2" cy="12" r=".6" fill="currentColor" /><circle cx="2" cy="19" r=".6" fill="currentColor" /></svg>,
  },
  {
    id: 'swaps',
    label: 'page.swaps',
    icon: <svg {...ICON_PROPS} aria-hidden="true"><path d="M7 4 3 8l4 4M3 8h13a4 4 0 0 1 0 8h-1M17 20l4-4-4-4" /></svg>,
  },
  {
    id: 'settings',
    label: 'page.settings',
    icon: <svg {...ICON_PROPS} aria-hidden="true"><circle cx="12" cy="12" r="3" /><path d="m19.4 15 .1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2v.1a2 2 0 1 1-4 0V19a1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0-1.2-2.9h-.1a2 2 0 1 1 0-4H3a1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 10 3V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0 1.2 2.9h.1a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.2 2.9Z" /></svg>,
  },
]

interface SidebarProps {
  active: PageId
  onNavigate: (page: PageId) => void
}

export default function Sidebar({ active, onNavigate }: SidebarProps) {
  return (
    <header className="appbar">
      <div className="appbar__inner">
        <div className="appbar__brand">
          <span className="appbar__mark" aria-hidden="true"><i /><i /><i /></span>
          <span className="appbar__wordmark">LoL Pick<span>Tracker</span></span>
        </div>

        <nav className="appbar__nav" aria-label={t('app.navigation')}>
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`appbar__link${active === item.id ? ' appbar__link--active' : ''}`}
              aria-current={active === item.id ? 'page' : undefined}
              onClick={() => onNavigate(item.id)}
            >
              <span className="appbar__icon">{item.icon}</span>
              {t(item.label)}
            </button>
          ))}
        </nav>

        <div className="appbar__privacy">
          <span className="appbar__privacy-mark" aria-hidden="true" />
          <span>{t('app.localData')}</span>
        </div>
      </div>
    </header>
  )
}
