import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import SwapStatsPage from './SwapStatsPage'
import { coreRequest } from '../services/coreClient'
import type { DraftStats, PositionStats, SwapStats } from '../types/core'

vi.mock('../services/coreClient', () => ({
  coreRequest: vi.fn(),
}))

const mockedRequest = vi.mocked(coreRequest)

const EMPTY_SWAPS: SwapStats = {
  total_requests: 0,
  accepted: 0,
  rejected: 0,
  unknown: 0,
  matches_with_accepted: 0,
  matches_with_rejected_only: 0,
  matches_without_requests: 0,
  win_rate_when_accepted: 0,
  win_rate_when_rejected: 0,
  win_rate_without_requests: 0,
}

const EMPTY_POSITIONS: PositionStats = { items: [] }

const ZERO_BREAKDOWN = { games: 0, wins: 0, win_rate: 0 }

const EMPTY_DRAFT: DraftStats = {
  position_win_rates: [],
  pick_order_stats: [],
  timing_overall: {
    before: ZERO_BREAKDOWN,
    same_phase: ZERO_BREAKDOWN,
    after: ZERO_BREAKDOWN,
  },
  timing_by_position: [],
  champion_win_rates: [],
  swap_lane_pick_impact: [],
  swap_lane_matches: [],
}

const SEEDED_DRAFT: DraftStats = {
  position_win_rates: [
    { position: 'SUPPORT', games: 4, wins: 3, win_rate: 0.75 },
    { position: 'BOTTOM', games: 2, wins: 1, win_rate: 0.5 },
  ],
  pick_order_stats: [
    { pick_order: 1, games: 3, wins: 2, win_rate: 0.6667 },
    { pick_order: 2, games: 1, wins: 1, win_rate: 1 },
  ],
  timing_overall: {
    before: { games: 2, wins: 1, win_rate: 0.5 },
    same_phase: { games: 1, wins: 1, win_rate: 1 },
    after: { games: 1, wins: 0, win_rate: 0 },
  },
  timing_by_position: [
    {
      position: 'SUPPORT',
      before: { games: 2, wins: 1, win_rate: 0.5 },
      same_phase: { games: 1, wins: 1, win_rate: 1 },
      after: { games: 1, wins: 0, win_rate: 0 },
    },
  ],
  champion_win_rates: [{ champion_id: 43, games: 4, wins: 3, win_rate: 0.75 }],
  swap_lane_pick_impact: [
    {
      position: 'TOP',
      timing: 'ally_after',
      games: 5,
      wins: 4,
      win_rate: 0.8,
      gold_samples: 4,
      avg_gold_diff_15: 420,
      cs_samples: 5,
      avg_cs_diff_15: 8.2,
      xp_samples: 4,
      avg_xp_diff_15: 115,
    },
  ],
  swap_lane_matches: [
    {
      riot_match_id: 'NA1-1234',
      started_at: '2026-05-01T18:00:00Z',
      queue_id: 420,
      position: 'TOP',
      ally_champion_id: 10,
      enemy_champion_id: 103,
      timing: 'ally_after',
      ally_pick_phase: 5,
      enemy_pick_phase: 4,
      player_win: true,
      gold_diff_15: 420,
      cs_diff_15: 8,
      xp_diff_15: 115,
    },
  ],
}

function routeEmpty(): void {
  mockedRequest.mockImplementation(((method: string) => {
    if (method === 'stats.swaps') return Promise.resolve(EMPTY_SWAPS)
    if (method === 'stats.positions') return Promise.resolve(EMPTY_POSITIONS)
    if (method === 'stats.draft') return Promise.resolve(EMPTY_DRAFT)
    return Promise.reject(new Error(`unexpected method: ${method}`))
  }) as never)
}

beforeEach(() => {
  routeEmpty()
})

describe('SwapStatsPage', () => {
  it('queries swap, position and draft statistics', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByText('Total requests')).toBeInTheDocument()
    expect(mockedRequest).toHaveBeenCalledWith('stats.swaps', {})
    expect(mockedRequest).toHaveBeenCalledWith('stats.positions', {})
    expect(mockedRequest).toHaveBeenCalledWith('stats.draft', {})
  })

  it('renders zeros for an empty database', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByTestId('stat-Total requests')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Accepted')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Rejected')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Unknown outcomes')).toHaveTextContent('0')
  })

  it('shows empty states when no swap or draft data exists', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByText('No swap data yet')).toBeInTheDocument()
    expect(screen.getByText('No draft data yet')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('renders seeded statistics', async () => {
    mockedRequest.mockImplementation(((method: string) => {
      if (method === 'stats.swaps') {
        return Promise.resolve({
          ...EMPTY_SWAPS,
          total_requests: 9,
          accepted: 6,
          rejected: 3,
          matches_with_accepted: 5,
          matches_with_rejected_only: 3,
          matches_without_requests: 4,
          win_rate_when_accepted: 0.8,
          win_rate_when_rejected: 0.3333,
          win_rate_without_requests: 0.5,
        } satisfies SwapStats)
      }
      if (method === 'stats.positions') {
        return Promise.resolve({
          items: [
            {
              position: 'TOP',
              requests: 5,
              accepted: 4,
              rejected: 1,
              unknown: 0,
              acceptance_rate: 0.8,
              win_rate_when_accepted: 0.75,
            },
          ],
        } satisfies PositionStats)
      }
      return Promise.resolve(EMPTY_DRAFT)
    }) as never)

    render(<SwapStatsPage />)

    expect(await screen.findByTestId('stat-Accepted')).toHaveTextContent('6')
    const table = await screen.findByRole('table')
    const cells = within(table).getAllByRole('row')[1]
    expect(within(cells).getByText('Top')).toBeInTheDocument()
    expect(within(cells).getByText('5')).toBeInTheDocument()
    expect(within(cells).getByText('80.0%')).toBeInTheDocument()
  })

  it('renders draft win rates, pick order, lane timing and champion stats', async () => {
    mockedRequest.mockImplementation(((method: string) => {
      if (method === 'stats.swaps') return Promise.resolve(EMPTY_SWAPS)
      if (method === 'stats.positions') return Promise.resolve(EMPTY_POSITIONS)
      if (method === 'stats.draft') return Promise.resolve(SEEDED_DRAFT)
      return Promise.reject(new Error(`unexpected method: ${method}`))
    }) as never)

    render(<SwapStatsPage />)

    const laneRegion = await screen.findByRole('region', { name: 'Win rate by final lane' })
    const supportLaneRow = within(laneRegion).getByText('Support').closest('tr')
    expect(supportLaneRow).not.toBeNull()
    expect(within(supportLaneRow!).getByText('4')).toBeInTheDocument()
    expect(within(supportLaneRow!).getByText('75.0%')).toBeInTheDocument()

    const orderRegion = screen.getByRole('region', { name: 'Win rate by pick order' })
    const firstPickRow = within(orderRegion).getByText('Pick 1').closest('tr')
    expect(firstPickRow).not.toBeNull()
    expect(within(firstPickRow!).getByText('3')).toBeInTheDocument()
    expect(within(firstPickRow!).getByText('66.7%')).toBeInTheDocument()

    const timingRegion = screen.getByRole('region', { name: 'Pick timing vs enemy same lane' })
    expect(within(timingRegion).getByText('Picked before counterpart')).toBeInTheDocument()
    expect(within(timingRegion).getByText('Picked after counterpart')).toBeInTheDocument()
    const supportTimingRow = within(timingRegion).getByText('Support').closest('tr')
    expect(supportTimingRow).not.toBeNull()
    expect(within(supportTimingRow!).getByText('50.0%')).toBeInTheDocument()
    expect(within(supportTimingRow!).getByText('100.0%')).toBeInTheDocument()
    expect(within(supportTimingRow!).getByText('0.0%')).toBeInTheDocument()
    expect(within(supportTimingRow!).getByText('2 games')).toBeInTheDocument()

    const championRegion = screen.getByRole('region', { name: 'Win rate by champion' })
    expect(within(championRegion).getByText('75.0%')).toBeInTheDocument()
  })

  it('shows an error state when the core fails', async () => {
    mockedRequest.mockRejectedValue(new Error('core down'))
    render(<SwapStatsPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('core down')
  })
})
