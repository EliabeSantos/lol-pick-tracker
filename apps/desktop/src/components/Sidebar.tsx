import { ArrowLeftRight, ChartNoAxesCombined, History, Settings2, type LucideIcon } from 'lucide-react'
import { t, type TranslationKey } from '../i18n'

export type PageId = 'overview' | 'history' | 'swaps' | 'settings'

interface NavItem {
  id: PageId
  label: TranslationKey
  icon: LucideIcon
}

const NAV_ITEMS: NavItem[] = [
  {
    id: 'overview',
    label: 'page.overview',
    icon: ChartNoAxesCombined,
  },
  {
    id: 'history',
    label: 'page.history',
    icon: History,
  },
  {
    id: 'swaps',
    label: 'page.swaps',
    icon: ArrowLeftRight,
  },
  {
    id: 'settings',
    label: 'page.settings',
    icon: Settings2,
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
          <span className="appbar__mark" aria-hidden="true"><ArrowLeftRight size={18} strokeWidth={2} /></span>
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
              <span className="appbar__icon"><item.icon size={16} strokeWidth={1.7} aria-hidden="true" /></span>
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
