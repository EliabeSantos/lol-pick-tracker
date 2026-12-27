import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import OverviewPage from './OverviewPage'
import { coreRequest } from '../services/coreClient'
import type { OverviewStats } from '../types/core'

vi.mock('../services/coreClient', () => ({
  coreRequest: vi.fn(),
}))

const mockedRequest = vi.mocked(coreRequest)

const EMPTY_STATS: OverviewStats = {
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

const SEEDED_STATS: OverviewStats = {
  ...EMPTY_STATS,
  total_matches: 12,
  total_swap_requests: 7,
  accepted_swaps: 5,
  rejected_swaps: 2,
  win_rate_after_accept: 0.6,
  win_rate_without_swap: 0.4167,
  matches_with_accepted_swap: 5,
  matches_without_accepted_swap: 7,
  known_results_with_accepted_swap: 5,
  known_results_without_accepted_swap: 7,
}

beforeEach(() => {
  mockedRequest.mockResolvedValue(EMPTY_STATS)
})

describe('OverviewPage', () => {
  it('requests overview statistics from the core', async () => {
    render(<OverviewPage />)
    expect(await screen.findByText('Total matches tracked')).toBeInTheDocument()
    expect(mockedRequest).toHaveBeenCalledWith('stats.overview', {})
  })

  it('renders zeros for an empty database', async () => {
    render(<OverviewPage />)
    expect(await screen.findByTestId('stat-Total matches tracked')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Total swap requests')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Accepted swaps')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Rejected swaps')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Win rate after accepting swaps')).toHaveTextContent('—')
    expect(screen.getByTestId('stat-Win rate without swaps')).toHaveTextContent('—')
  })

  it('renders real numbers from the core response', async () => {
    mockedRequest.mockResolvedValue(SEEDED_STATS)
    render(<OverviewPage />)
    expect(await screen.findByTestId('stat-Total matches tracked')).toHaveTextContent('12')
    expect(screen.getByTestId('stat-Accepted swaps')).toHaveTextContent('5')
    expect(screen.getByTestId('stat-Win rate after accepting swaps')).toHaveTextContent('60.0%')
    expect(screen.getByTestId('stat-Win rate without swaps')).toHaveTextContent('41.7%')
  })

  it('shows an error state when the core is unavailable', async () => {
    mockedRequest.mockRejectedValue(new Error('core unavailable'))
    render(<OverviewPage />)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByText('core unavailable')).toBeInTheDocument()
  })

  it('retries when the user clicks try again', async () => {
    const user = userEvent.setup()
    mockedRequest.mockRejectedValueOnce(new Error('boom')).mockResolvedValue(EMPTY_STATS)
    render(<OverviewPage />)

    await user.click(await screen.findByRole('button', { name: 'Try again' }))
    expect(await screen.findByTestId('stat-Total matches tracked')).toHaveTextContent('0')
    expect(mockedRequest).toHaveBeenCalledTimes(2)
  })
})
