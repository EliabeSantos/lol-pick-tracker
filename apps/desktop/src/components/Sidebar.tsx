import type { ReactElement } from 'react'
import { t, type TranslationKey } from '../i18n'

export type PageId = 'overview' | 'history' | 'swaps' | 'settings'

interface NavItem {
  id: PageId
  label: TranslationKey
  icon: ReactElement
}

const ICON_PROPS = {
  width: 18,
  height: 18,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.8,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
}

const NAV_ITEMS: NavItem[] = [
  {
    id: 'overview',
    label: 'page.overview',
    icon: (
      <svg {...ICON_PROPS} aria-hidden="true">
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <rect x="14" y="14" width="7" height="7" rx="1.5" />
      </svg>
    ),
  },
  {
    id: 'history',
    label: 'page.history',
    icon: (
      <svg {...ICON_PROPS} aria-hidden="true">
        <path d="M8 6h13M8 12h13M8 18h13" />
        <circle cx="3.5" cy="6" r="1.2" />
        <circle cx="3.5" cy="12" r="1.2" />
        <circle cx="3.5" cy="18" r="1.2" />
      </svg>
    ),
  },
  {
    id: 'swaps',
    label: 'page.swaps',
    icon: (
      <svg {...ICON_PROPS} aria-hidden="true">
        <path d="M7 4 3 8l4 4" />
        <path d="M3 8h13a4 4 0 0 1 0 8h-1" />
        <path d="m17 20 4-4-4-4" />
      </svg>
    ),
  },
  {
    id: 'settings',
    label: 'page.settings',
    icon: (
      <svg {...ICON_PROPS} aria-hidden="true">
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1.03 1.56V21a2 2 0 1 1-4 0v-.09A1.7 1.7 0 0 0 8.9 19.3a1.7 1.7 0 0 0-1.87.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.7 1.7 0 0 0 4.7 15a1.7 1.7 0 0 0-1.56-1.03H3a2 2 0 1 1 0-4h.09A1.7 1.7 0 0 0 4.7 8.9a1.7 1.7 0 0 0-.34-1.87l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.7 1.7 0 0 0 9 4.7a1.7 1.7 0 0 0 1-1.56V3a2 2 0 1 1 4 0v.09a1.7 1.7 0 0 0 1.03 1.56 1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.7 1.7 0 0 0 19.3 9v.09a1.7 1.7 0 0 0 1.56 1H21a2 2 0 1 1 0 4h-.09a1.7 1.7 0 0 0-1.51 1z" />
      </svg>
    ),
  },
]

interface SidebarProps {
  active: PageId
  onNavigate: (page: PageId) => void
}

export default function Sidebar({ active, onNavigate }: SidebarProps) {
  return (
    <aside className="sidebar">
      <div className="sidebar__brand">
        <span className="sidebar__logo" aria-hidden="true">
          <svg viewBox="0 0 28 28" width="28" height="28" fill="none">
            <path d="M5 9.5h14.5l-3-3M23 18.5H8.5l3 3" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M20.5 9.5a7.5 7.5 0 0 1 0 9M7.5 18.5a7.5 7.5 0 0 1 0-9" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
        </span>
        <div className="sidebar__brand-text">
          <span className="sidebar__title">{t('app.title')}</span>
          <span className="sidebar__subtitle">{t('app.brandSubtitle')}</span>
        </div>
      </div>

      <nav className="sidebar__nav" aria-label={t('app.navigation')}>
        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`sidebar__link${active === item.id ? ' sidebar__link--active' : ''}`}
            aria-current={active === item.id ? 'page' : undefined}
            onClick={() => onNavigate(item.id)}
          >
            <span className="sidebar__icon">{item.icon}</span>
            {t(item.label)}
          </button>
        ))}
      </nav>

      <footer className="sidebar__footer">
        <span>{t('app.localData')}</span>
        <span className="sidebar__footer-dim">{t('app.noRiotAccount')}</span>
      </footer>
    </aside>
  )
}
