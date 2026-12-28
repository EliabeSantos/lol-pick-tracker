import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App'
import { coreRequest } from './services/coreClient'
import type { AppSettings, DraftStats, MatchPage, OverviewStats, PositionStats, SwapStats } from './types/core'

vi.mock('./services/coreClient', () => ({
  coreRequest: vi.fn(),
}))

const mockedRequest = vi.mocked(coreRequest)

const EMPTY_OVERVIEW: OverviewStats = {
  total_matches: 0,
  total_swap_requests: 0,
  accepted_swaps: 0,
  rejected_swaps: 0,
  unknown_swap_outcomes: 0,
  win_rate_after_accept: 0,
  win_rate_without_swap: 0,
  matches_with_accepted_swap: 0,
  matches_without_accepted_swap: 0,
  known_results_with_accepted_swap: 0,
  known_results_without_accepted_swap: 0,
  wins: 0,
  losses: 0,
  unknown_results: 0,
  overall_win_rate: 0,
  average_duration_seconds: 0,
  incoming_swap_requests: 0,
  outgoing_swap_requests: 0,
  incoming_acceptance_rate: 0,
  outgoing_acceptance_rate: 0,
  most_played_champion_id: null,
  most_played_champion_games: 0,
  most_played_position: null,
  most_played_position_games: 0,
  recent_matches: [],
}

const EMPTY_MATCH_PAGE: MatchPage = {
  items: [],
  total: 0,
  page: 1,
  page_size: 10,
  pages: 0,
  notice: null,
}

const EMPTY_SWAPS: SwapStats = {
  total_requests: 0,
  accepted: 0,
  rejected: 0,
  unknown: 0,
  matches_with_accepted: 0,
  matches_with_rejected_only: 0,
  matches_without_requests: 0,
  known_results_when_accepted: 0,
  known_results_when_rejected: 0,
  known_results_without_requests: 0,
  win_rate_when_accepted: 0,
  win_rate_when_rejected: 0,
  win_rate_without_requests: 0,
}

const EMPTY_DRAFT: DraftStats = {
  position_win_rates: [],
  pick_order_stats: [],
  weekday_win_rates: [],
  hour_win_rates: [],
  timing_overall: {
    before: { games: 0, wins: 0, win_rate: 0 },
    same_phase: { games: 0, wins: 0, win_rate: 0 },
    after: { games: 0, wins: 0, win_rate: 0 },
  },
  timing_by_position: [],
  champion_win_rates: [],
  swap_lane_pick_impact: [],
  swap_lane_matches: [],
  swap_lane_coverage: {
    accepted_swap_matches: 0,
    with_known_result: 0,
    with_resolved_lane_pair: 0,
    analyzed_matches: 0,
    rejected_swap_matches: 0,
    rejected_with_known_result: 0,
    rejected_with_resolved_lane_pair: 0,
    rejected_analyzed_matches: 0,
  },
}

const SETTINGS: AppSettings = {
  app_version: '0.1.0',
  data_dir: '/data',
  db_path: '/data/pick_tracker.db',
  user_puuid: null,
  collector: 'none',
  collector_running: false,
  lcu: { lockfile_path: '(not configured)', lockfile_found: false, running: false },
}

/** Routes every core method to its empty-database response. */
function routeCoreRequests(): void {
  mockedRequest.mockImplementation(((method: string) => {
    switch (method) {
      case 'stats.overview':
        return Promise.resolve(EMPTY_OVERVIEW)
      case 'matches.list':
        return Promise.resolve(EMPTY_MATCH_PAGE)
      case 'stats.swaps':
        return Promise.resolve(EMPTY_SWAPS)
      case 'stats.positions':
        return Promise.resolve({ items: [] } satisfies PositionStats)
      case 'stats.draft':
        return Promise.resolve(EMPTY_DRAFT)
      case 'settings.get':
      case 'settings.update':
        return Promise.resolve(SETTINGS)
      default:
        return Promise.reject(new Error(`unexpected method: ${method}`))
    }
  }) as never)
}

beforeEach(() => {
  routeCoreRequests()
})

describe('App', () => {
  it('renders the sidebar navigation with all sections', () => {
    render(<App />)
    const nav = screen.getByRole('navigation', { name: 'Main navigation' })
    const labels = within(nav)
      .getAllByRole('button')
      .map((button) => button.textContent)
    expect(labels).toEqual(['Overview', 'Match History', 'Statistics', 'Settings'])
  })

  it('opens on the overview page fed by the core', async () => {
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Overview' })).toBeInTheDocument()
    expect(mockedRequest).toHaveBeenCalledWith('stats.overview', {})
    expect(screen.getByTestId('stat-Total matches tracked')).toHaveTextContent('0')
  })

  it('navigates to match history and shows the empty state', async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getByRole('button', { name: 'Match History' }))
    expect(await screen.findByText('No matches yet')).toBeInTheDocument()
    expect(mockedRequest).toHaveBeenCalledWith('matches.list', expect.anything())
  })

  it('navigates to statistics', async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getByRole('button', { name: 'Statistics' }))
    expect(await screen.findByText('Total requests')).toBeInTheDocument()
  })

  it('navigates to settings and shows the version', async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getByRole('button', { name: 'Settings' }))
    expect(await screen.findByTestId('app-version')).toHaveTextContent('0.1.0')
    expect(screen.getByTestId('lcu-status')).toHaveTextContent('not detected')
  })
})
